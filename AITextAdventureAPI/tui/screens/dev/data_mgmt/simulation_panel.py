"""
Simulation panel for the dev data-management screen.

Lets the developer configure a party + hostile mob from seed data, then run
a CombatSimulation and inspect the round-by-round log — all without leaving
the TUI.
"""

from __future__ import annotations

from typing import Any, List, Optional, Dict, Tuple

from rich.markup import escape as rich_escape
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, ScrollableContainer, Vertical
from textual.widgets import Button, Input, Label, ListItem, ListView, Select, Static

# ── helpers ──────────────────────────────────────────────────────────────────

_FOCUSES = ["technique", "spirit", "magic", "tech", "skill"]
_REGIONS = [
    "DESERT", "FOREST", "GRASSLAND", "MOUNTAINS", "SHALLOWS", "SNOW", "SWAMP",
]
_POOL_TYPES = ["region", "city", "dungeon"]
_PARTY_COMP = ["focused", "mixed"]
_PARTY_BUILD = ["generated", "roster"]
_MOB_TYPES = [
    "any",
    "scout_squad",
    "raiding_party",
    "bruiser_squad",
    "mob_squad",
    "delta_squad",
    "mega_boss_battle",
]

_PARTY_SIZES  = ["1", "2", "3", "4", "5"]
_MOB_SIZES    = ["1", "2", "3", "4", "5"]
_LEVELS       = [str(i) for i in range(1, 111)]


def _location_options_for_pool(pool: str) -> List[Tuple[str, str]]:
    p = str(pool or "region").lower()
    if p == "city":
        try:
            import game.constants as const  # noqa: PLC0415
            keys = sorted((getattr(const, "CITY_DATA", {}) or {}).keys())
            return [(k, k) for k in keys] or [("forest_small_city", "forest_small_city")]
        except Exception:
            return [("forest_small_city", "forest_small_city")]
    if p == "dungeon":
        try:
            import game.constants as const  # noqa: PLC0415
            ids = [str(d.get("dungeon_id")) for d in (getattr(const, "DUNGEON_SETTINGS", None) or []) if isinstance(d, dict) and d.get("dungeon_id")]
            ids = sorted(set(ids))
            return [(d, d) for d in ids] or [("grand_mausoleum", "grand_mausoleum")]
        except Exception:
            return [("grand_mausoleum", "grand_mausoleum")]
    return [(r, r) for r in _REGIONS]


def _character_options() -> List[Tuple[str, str]]:
    try:
        import game.constants as const  # noqa: PLC0415
        out: List[Tuple[str, str]] = []
        core_map = getattr(const, "CHARACTER_CLASS_MAP", {}) or {}
        for cid, cname in core_map.items():
            out.append((f"{cname} ({cid})", str(cid)))

        seen = {v for _, v in out}
        for seed in (getattr(const, "ATTAINABLE_PLAYER_CHARACTERS", None) or []):
            if not isinstance(seed, dict):
                continue
            sid = str(seed.get("id") or "").strip()
            if not sid or sid in seen:
                continue
            sname = str(seed.get("name") or sid)
            out.append((f"{sname} ({sid})", sid))
            seen.add(sid)
        return out or [("Chock (technique)", "technique")]
    except Exception:
        return [("Chock (technique)", "technique")]


class SimulationPanel(Vertical):
    """Full-replacement widget for #dm-detail-panel when the Simulation tab is active."""

    DEFAULT_CSS = """
    SimulationPanel {
        width: 100%;
        height: 100%;
        padding: 1 2;
        overflow-y: auto;
    }

    #sim-config-row {
        height: auto;
        width: 100%;
        margin-bottom: 1;
    }

    #sim-party-col, #sim-hostile-col {
        width: 1fr;
        height: auto;
        border: solid $accent 30%;
        padding: 1 1;
        margin-right: 1;
    }

    #sim-hostile-col {
        margin-right: 0;
    }

    .sim-section-header {
        width: 100%;
        height: 1;
        text-style: bold;
        color: $accent;
        margin-bottom: 1;
    }

    .sim-row {
        height: auto;
        width: 100%;
        margin-bottom: 1;
        align: left middle;
    }

    .sim-label {
        width: 12;
        content-align: left middle;
        color: $text 70%;
    }

    SimulationPanel Select {
        width: 1fr;
    }

    SimulationPanel Input {
        width: 1fr;
    }

    #sim-run-btn {
        margin-top: 1;
        width: 100%;
        min-width: 12;
    }

    #sim-output-row {
        height: 1fr;
        width: 100%;
        margin-top: 1;
    }

    #sim-left-col, #sim-right-col {
        width: 1fr;
        height: 100%;
        border: solid $accent 20%;
        padding: 0 1;
    }

    #sim-left-col {
        margin-right: 1;
    }

    #sim-right-col {
        margin-right: 0;
    }

    #sim-left-header, #sim-right-header {
        height: 1;
        text-style: bold;
        color: $accent;
        margin-top: 1;
        margin-bottom: 1;
    }

    #sim-left-log, #sim-right-log {
        height: 1fr;
        min-height: 12;
        border: solid $accent 20%;
        padding: 0 1;
        overflow-y: auto;
    }

    #sim-status {
        height: 1;
        color: $text 60%;
        margin-top: 1;
    }
    """

    def compose(self) -> ComposeResult:
        char_opts = _character_options()
        loc_opts = _location_options_for_pool("region")
        with Horizontal(id="sim-config-row"):
            with Vertical(id="sim-party-col"):
                yield Static("── Party ──", classes="sim-section-header")
                with Horizontal(classes="sim-row"):
                    yield Label("Build", classes="sim-label")
                    yield Select(
                        [("Generated", "generated"), ("Roster", "roster")],
                        value="generated",
                        id="sim-party-build",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Size", classes="sim-label")
                    yield Select(
                        [(s, s) for s in _PARTY_SIZES],
                        value="1",
                        id="sim-party-size",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Level", classes="sim-label")
                    yield Select(
                        [(l, l) for l in _LEVELS],
                        value="10",
                        id="sim-party-level",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Focus", classes="sim-label")
                    yield Select(
                        [(f.title(), f) for f in _FOCUSES],
                        value="technique",
                        id="sim-party-focus",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Comp", classes="sim-label")
                    yield Select(
                        [("Focused", "focused"), ("Mixed", "mixed")],
                        value="mixed",
                        id="sim-party-comp",
                        allow_blank=False,
                    )
                for i in range(1, 6):
                    with Horizontal(classes="sim-row"):
                        yield Label(f"P{i}", classes="sim-label")
                        yield Select(
                            char_opts,
                            value=(char_opts[(i - 1) % len(char_opts)][1] if char_opts else "technique"),
                            id=f"sim-party-slot-{i}",
                            allow_blank=False,
                        )

            with Vertical(id="sim-hostile-col"):
                yield Static("── Hostiles ──", classes="sim-section-header")
                with Horizontal(classes="sim-row"):
                    yield Label("Pool", classes="sim-label")
                    yield Select(
                        [("Region", "region"), ("City", "city"), ("Dungeon", "dungeon")],
                        value="region",
                        id="sim-hostile-pool",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Location", classes="sim-label")
                    yield Select(
                        loc_opts,
                        value=(loc_opts[0][1] if loc_opts else "FOREST"),
                        id="sim-hostile-location",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Mob", classes="sim-label")
                    yield Select(
                        [(m, m) for m in _MOB_TYPES],
                        value="any",
                        id="sim-hostile-mobtype",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Boss", classes="sim-label")
                    yield Select(
                        [("No", "no"), ("Yes", "yes")],
                        value="no",
                        id="sim-hostile-boss",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Count", classes="sim-label")
                    yield Select(
                        [(s, s) for s in _MOB_SIZES],
                        value="1",
                        id="sim-hostile-count",
                        allow_blank=False,
                    )
                with Horizontal(classes="sim-row"):
                    yield Label("Level", classes="sim-label")
                    yield Select(
                        [(l, l) for l in _LEVELS],
                        value="10",
                        id="sim-hostile-level",
                        allow_blank=False,
                    )

        yield Button("▶  Run Simulation", id="sim-run-btn", variant="success")

        with Horizontal(id="sim-output-row"):
            with Vertical(id="sim-left-col"):
                yield Static("── Circumstance + Simulator Output ──", id="sim-left-header")
                yield ScrollableContainer(
                    Static("Configure party and hostiles, then press Run.", id="sim-left-text"),
                    id="sim-left-log",
                )
            with Vertical(id="sim-right-col"):
                yield Static("── Results + Suggestions (Empirical) ──", id="sim-right-header")
                yield ScrollableContainer(
                    Static("Results and balancing suggestions will appear here.", id="sim-right-text"),
                    id="sim-right-log",
                )

        yield Static("", id="sim-status")

    # ── public API ────────────────────────────────────────────────────────

    def on_select_changed(self, event: Select.Changed) -> None:
        sid = event.select.id or ""
        if sid == "sim-hostile-pool":
            pool = self._get_select_value("sim-hostile-pool", "region")
            opts = _location_options_for_pool(pool)
            if not opts:
                opts = [("FOREST", "FOREST")]
            loc_sel = self.query_one("#sim-hostile-location", Select)
            loc_sel.set_options(opts)
            loc_sel.value = opts[0][1]
        if sid == "sim-party-build":
            build_mode = self._get_select_value("sim-party-build", "generated")
            show_slots = (build_mode == "roster")
            for i in range(1, 6):
                try:
                    self.query_one(f"#sim-party-slot-{i}", Select).display = show_slots
                except Exception:
                    pass

    def on_mount(self) -> None:
        # initialize conditional controls
        build_mode = self._get_select_value("sim-party-build", "generated")
        show_slots = (build_mode == "roster")
        for i in range(1, 6):
            try:
                self.query_one(f"#sim-party-slot-{i}", Select).display = show_slots
            except Exception:
                pass
        pool = self._get_select_value("sim-hostile-pool", "region")
        opts = _location_options_for_pool(pool)
        if opts:
            try:
                loc_sel = self.query_one("#sim-hostile-location", Select)
                loc_sel.set_options(opts)
                loc_sel.value = opts[0][1]
            except Exception:
                pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "sim-run-btn":
            event.stop()
            self._run_simulation()

    # ── internal ─────────────────────────────────────────────────────────

    def _get_select_value(self, select_id: str, fallback: str) -> str:
        try:
            sel = self.query_one(f"#{select_id}", Select)
            v = sel.value
            return str(v) if v is not None and v != Select.BLANK else fallback
        except Exception:
            return fallback

    def _get_party_slots(self, size: int) -> List[str]:
        vals: List[str] = []
        for i in range(1, max(1, size) + 1):
            vals.append(self._get_select_value(f"sim-party-slot-{i}", "technique"))
        return vals

    @work(thread=True, exclusive=True)
    def _run_simulation(self) -> None:
        self.app.call_from_thread(self._set_status, "Running…")
        self.app.call_from_thread(self._set_left, "[dim]Initialising…[/dim]")
        self.app.call_from_thread(self._set_right, "[dim]Building diagnostics…[/dim]")
        try:
            party_size = int(self._get_select_value("sim-party-size",  "1"))
            payload = _execute_simulation(
                party_size=party_size,
                party_level=int(self._get_select_value("sim-party-level", "10")),
                party_focus=self._get_select_value("sim-party-focus", "technique"),
                party_comp=self._get_select_value("sim-party-comp", "mixed"),
                party_build=self._get_select_value("sim-party-build", "generated"),
                party_slots=self._get_party_slots(party_size),
                hostile_pool=self._get_select_value("sim-hostile-pool", "region"),
                hostile_location=self._get_select_value("sim-hostile-location", "FOREST"),
                hostile_mob_type=self._get_select_value("sim-hostile-mobtype", "any"),
                hostile_include_boss=(self._get_select_value("sim-hostile-boss", "no") == "yes"),
                hostile_count=int(self._get_select_value("sim-hostile-count", "1")),
                hostile_level=int(self._get_select_value("sim-hostile-level", "10")),
            )
            left_lines = payload.get("left", [])
            right_lines = payload.get("right", [])
        except Exception as exc:  # noqa: BLE001
            left_lines = [f"[red]Simulation error: {rich_escape(str(exc))}[/red]"]
            right_lines = ["[yellow]No diagnostics produced due to simulation error.[/yellow]"]

        self.app.call_from_thread(self._set_left, "\n".join(left_lines))
        self.app.call_from_thread(self._set_right, "\n".join(right_lines))
        self.app.call_from_thread(self._set_status, "Done.")

    def _set_left(self, markup: str) -> None:
        try:
            self.query_one("#sim-left-text", Static).update(markup)
        except Exception:
            pass

    def _set_right(self, markup: str) -> None:
        try:
            self.query_one("#sim-right-text", Static).update(markup)
        except Exception:
            pass

    def _set_status(self, text: str) -> None:
        try:
            self.query_one("#sim-status", Static).update(f"[dim]{rich_escape(text)}[/dim]")
        except Exception:
            pass


# ── simulation runner (pure logic, called from worker thread) ────────────────

def _execute_simulation(
    *,
    party_size: int,
    party_level: int,
    party_focus: str,
    party_comp: str,
    party_build: str,
    party_slots: List[str],
    hostile_pool: str,
    hostile_location: str,
    hostile_mob_type: str,
    hostile_include_boss: bool,
    hostile_count: int,
    hostile_level: int,
) -> dict:
    from combat_balancing_simulation.player_generator import generate_player  # noqa: PLC0415
    from combat_balancing_simulation.run_hostile_generator import (  # noqa: PLC0415
        pick_hostiles_from_filters,
        _hostile_to_patch,
        _estimate_player_baseline_power,
    )
    from combat_balancing_simulation.combat_simulator import CombatSimulation  # noqa: PLC0415
    from game.objects.player_game import PlayerGame  # noqa: PLC0415
    from game.objects.player import generate_player_from_attainable_character_seed  # noqa: PLC0415
    import game.constants as const  # noqa: PLC0415

    _FOCUSES_CYCLE = ["technique", "spirit", "magic", "tech", "skill"]

    # ── Build party ───────────────────────────────────────────────────────
    pg = PlayerGame()
    players = []

    roster_map = {
        str(s.get("id")): dict(s)
        for s in (getattr(const, "ATTAINABLE_PLAYER_CHARACTERS", None) or [])
        if isinstance(s, dict) and s.get("id")
    }
    class_map = getattr(const, "CHARACTER_NPC_CLASS_MAP", {}) or {}

    for i in range(max(1, party_size)):
        build_mode = str(party_build or "generated").lower()
        selected = str((party_slots[i] if i < len(party_slots) else "") or "").strip()

        p = None
        if build_mode == "roster" and selected:
            if selected in roster_map:
                seed = dict(roster_map[selected])
                seed["level"] = int(party_level)
                p = generate_player_from_attainable_character_seed(seed)
            if p is None:
                focus = class_map.get(selected) or (selected if selected in _FOCUSES_CYCLE else party_focus)
                p = generate_player(
                    name=f"P{i + 1}_{selected[:3].title()}",
                    focus=focus,
                    target_level=party_level,
                    player_game=pg,
                    seed=1337 + i,
                )
                if selected not in _FOCUSES_CYCLE:
                    p.npc_id = selected
        else:
            use_mixed = str(party_comp or "mixed").lower() == "mixed"
            focus = _FOCUSES_CYCLE[i % len(_FOCUSES_CYCLE)] if use_mixed else party_focus
            p = generate_player(
                name=f"P{i + 1}_{focus[:3].title()}",
                focus=focus,
                target_level=party_level,
                player_game=pg,
                seed=1337 + i,
            )

        if p is None:
            continue
        players.append(p)
        pg.add_character(p)

    region = city = dungeon = None
    loc = str(hostile_location or "").strip()
    pool = str(hostile_pool or "region").lower()
    if pool == "city":
        city = loc.lower()
    elif pool == "dungeon":
        dungeon = loc.lower()
    else:
        region = loc.upper()

    selected = pick_hostiles_from_filters(
        count=max(1, hostile_count),
        region=region,
        city=city,
        dungeon=dungeon,
        level=hostile_level,
        include_boss=bool(hostile_include_boss),
        seed=7331,
        mob_type=hostile_mob_type,
    )
    if not selected:
        return {
            "left": [
                f"[yellow]No hostiles found for pool={pool!r}, location={rich_escape(loc)!r}, "
                f"level={hostile_level}, include_boss={hostile_include_boss}, mob_type={hostile_mob_type}.[/yellow]"
            ],
            "right": ["[yellow]No diagnostics available.[/yellow]"],
        }

    hostiles = [h for _, _, h in selected]

    # ── Run simulation ────────────────────────────────────────────────────
    sim = CombatSimulation(pg, hostiles)
    left_lines: List[str] = []
    right_lines: List[str] = []

    # Circumstance block
    party_names = ", ".join(rich_escape(p.name) for p in players)
    hostile_names = ", ".join(rich_escape(h.name) for h in hostiles)
    left_lines.append("[bold]Circumstance[/bold]")
    left_lines.append(
        f"[bold]Party   :[/bold] {party_names}  (Lv.{party_level} focus={party_focus} comp={party_comp} build={party_build})"
    )
    left_lines.append(
        f"[bold]Hostiles:[/bold] {hostile_names}  (pool={pool} location={rich_escape(loc)} "
        f"mob={hostile_mob_type} Lv.{hostile_level} boss={hostile_include_boss})"
    )
    left_lines.append("")
    left_lines.append("[bold]Simulator Output[/bold]")

    MAX_ROUNDS = 350
    round_num = 0

    while round_num < MAX_ROUNDS:
        players_alive = sim.is_player_annhilation()
        hostiles_alive = sim.is_hostile_annhilation()
        if not players_alive or not hostiles_alive:
            break

        unit = sim.next_active_unit()
        if unit is None:
            break

        actor = unit.entity
        if unit._is_player():
            target_unit = next((u for u in sim.units if (not u._is_player()) and u.is_alive()), None)
            if target_unit is None:
                break
            result = sim.perform_unit_action(unit, {"type": "attack", "targets": [target_unit]})
        else:
            result = sim.perform_unit_action(unit, {"type": "auto"})

        round_num += 1

        msg = ""
        if isinstance(result, dict):
            msgs = result.get("messages") or []
            if msgs:
                msg = rich_escape(str(msgs[0]))
        if not msg:
            msg = rich_escape(f"{getattr(actor, 'name', '?')} acted.")
        left_lines.append(f"  [cyan]T{round_num:>3}[/cyan]  {msg}")

    players_alive = sim.is_player_annhilation()
    hostiles_alive = sim.is_hostile_annhilation()

    left_lines.append("")
    if players_alive and not hostiles_alive:
        outcome = "PARTY WINS"
        left_lines.append("[green bold]Result: PARTY WINS[/green bold]")
    elif hostiles_alive and not players_alive:
        outcome = "PARTY WIPED"
        left_lines.append("[red bold]Result: PARTY WIPED[/red bold]")
    elif round_num >= MAX_ROUNDS:
        outcome = "MAX ROUNDS REACHED"
        left_lines.append("[yellow]Result: MAX ROUNDS REACHED (draw)[/yellow]")
    else:
        outcome = "COMBAT ENDED"
        left_lines.append("[dim]Result: Combat ended[/dim]")
    left_lines.append(f"[dim]Rounds: {round_num}[/dim]")

    # ── Empirical diagnostics block ───────────────────────────────────────
    player_baseline = _estimate_player_baseline_power(level=int(party_level), seed=101)
    right_lines.append("[bold]Results[/bold]")
    right_lines.append(f"Outcome: [bold]{outcome}[/bold]")
    right_lines.append(f"Rounds : {round_num}")
    right_lines.append(f"Player baseline score (Lv.{party_level}): {player_baseline:.2f}")
    right_lines.append("")

    diagnostics = [
        _hostile_to_patch(seed=s, hostile=h, source_key=rk, player_baseline=player_baseline)
        for rk, s, h in selected
    ]

    in_band = 0
    low_count = 0
    high_count = 0
    ratios: List[float] = []

    right_lines.append("[bold]Suggestions[/bold]")
    for d in diagnostics:
        dg = d.get("diagnostics", {})
        ratio = float(dg.get("power_ratio_vs_player", 0.0) or 0.0)
        lo = float(dg.get("target_ratio_low", 0.0) or 0.0)
        hi = float(dg.get("target_ratio_high", 0.0) or 0.0)
        ratios.append(ratio)
        if ratio < lo:
            low_count += 1
            status = "UNDER"
        elif ratio > hi:
            high_count += 1
            status = "OVER"
        else:
            in_band += 1
            status = "IN-BAND"

        right_lines.append(
            f"• {rich_escape(str(d.get('name') or d.get('seed_id') or 'hostile'))} "
            f"[{d.get('rarity')}] ratio={ratio:.3f} target={lo:.2f}-{hi:.2f} => {status}"
        )
        for s in (dg.get("suggestions") or []):
            right_lines.append(f"    - {rich_escape(str(s))}")

    right_lines.append("")
    avg_ratio = (sum(ratios) / len(ratios)) if ratios else 0.0
    right_lines.append("[bold]Empirical summary[/bold]")
    right_lines.append(f"Hostiles sampled: {len(diagnostics)}")
    right_lines.append(f"Average ratio   : {avg_ratio:.3f}")
    right_lines.append(f"In-band         : {in_band}")
    right_lines.append(f"Under target    : {low_count}")
    right_lines.append(f"Over target     : {high_count}")

    return {"left": left_lines, "right": right_lines}