"""
Simulation panel for the dev data-management screen.

Left side: combat playback output.
Right side: filters/setup and post-sim empirical results.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from rich.markup import escape as rich_escape
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, ScrollableContainer, Vertical
from textual.widgets import Button, Label, Select, Static

_FOCUSES = ["technique", "spirit", "magic", "tech", "skill"]
_REGIONS = ["DESERT", "FOREST", "GRASSLAND", "MOUNTAINS", "SHALLOWS", "SNOW", "SWAMP"]
_MOB_TYPES = [
    "any",
    "scout_squad",
    "raiding_party",
    "bruiser_squad",
    "mob_squad",
    "delta_squad",
    "mega_boss_battle",
]
_PARTY_SIZES = ["1", "2", "3", "4", "5"]
_MOB_SIZES = ["1", "2", "3", "4", "5"]
_LEVELS = [str(i) for i in range(1, 111)]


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

            ids = [
                str(d.get("dungeon_id"))
                for d in (getattr(const, "DUNGEON_SETTINGS", None) or [])
                if isinstance(d, dict) and d.get("dungeon_id")
            ]
            ids = sorted(set(ids))
            return [(d, d) for d in ids] or [("grand_mausoleum", "grand_mausoleum")]
        except Exception:
            return [("grand_mausoleum", "grand_mausoleum")]
    return [(r, r) for r in _REGIONS]


def _character_options() -> List[Tuple[str, str]]:
    # Prefer robust loading from constants; fall back to main_characters map.
    out: List[Tuple[str, str]] = []
    seen: set[str] = set()
    try:
        import game.constants as const  # noqa: PLC0415

        core_map = getattr(const, "CHARACTER_CLASS_MAP", {}) or {}
        for cid, cname in core_map.items():
            sid = str(cid)
            if sid in seen:
                continue
            out.append((f"{cname} ({sid})", sid))
            seen.add(sid)

        for seed in (getattr(const, "ATTAINABLE_PLAYER_CHARACTERS", None) or []):
            if not isinstance(seed, dict):
                continue
            sid = str(seed.get("id") or "").strip()
            if not sid or sid in seen:
                continue
            sname = str(seed.get("name") or sid)
            out.append((f"{sname} ({sid})", sid))
            seen.add(sid)
    except Exception:
        try:
            from game.region_seeds import main_characters as mc  # noqa: PLC0415

            core_map = getattr(mc, "CHARACTER_CLASS_MAP", {}) or {}
            for cid, cname in core_map.items():
                sid = str(cid)
                if sid in seen:
                    continue
                out.append((f"{cname} ({sid})", sid))
                seen.add(sid)
        except Exception:
            pass

    if not out:
        out = [
            ("Chock (technique)", "technique"),
            ("Kaera (spirit)", "spirit"),
            ("Moxie (magic)", "magic"),
            ("Kade (tech)", "tech"),
            ("Poise (skill)", "skill"),
        ]
    return out


class SimulationPanel(Vertical):
    DEFAULT_CSS = """
    SimulationPanel {
        width: 100%;
        height: 100%;
        padding: 1;
        overflow: hidden;
    }

    #sim-root {
        width: 100%;
        height: 1fr;
    }

    #sim-fight-col {
        width: 2fr;
        height: 1fr;
        border: solid $accent 30%;
        padding: 0 1;
        margin-right: 1;
    }

    #sim-fight-title {
        height: auto;
        text-style: bold;
        color: $accent;
        margin: 1 0;
    }

    #sim-output-log {
        width: 100%;
        height: 1fr;
        min-height: 16;
        overflow-y: auto;
        overflow-x: auto;
    }

    #sim-side-col {
        width: 54;
        min-width: 46;
        max-width: 64;
        height: 1fr;
        border: solid $accent 30%;
        padding: 0 1;
    }

    #sim-side-scroll {
        width: 100%;
        height: 1fr;
        overflow-y: auto;
    }

    .sim-section-header {
        width: 100%;
        height: auto;
        text-style: bold;
        color: $accent;
        margin: 1 0;
    }

    .sim-box {
        width: 100%;
        height: auto;
        border: solid $accent 20%;
        padding: 1;
        margin-bottom: 1;
    }

    .sim-row {
        height: auto;
        width: 100%;
        margin-bottom: 1;
        align: left middle;
    }

    .sim-label {
        width: 9;
        content-align: left middle;
        color: $text 70%;
    }

    SimulationPanel Select {
        width: 1fr;
    }

    #sim-run-btn {
        margin-top: 1;
        width: 100%;
        min-width: 12;
    }

    #sim-results-title {
        height: auto;
        text-style: bold;
        color: $accent;
        margin: 1 0;
    }

    #sim-results-log {
        width: 100%;
        height: 18;
        min-height: 10;
        border: solid $accent 20%;
        overflow-y: auto;
        overflow-x: auto;
        padding: 0 1;
    }

    #sim-status {
        height: auto;
        color: $text 60%;
        margin-top: 1;
    }
    """

    def compose(self) -> ComposeResult:
        char_opts = _character_options()
        self._all_char_opts = list(char_opts)
        self._updating_party_slots = False
        loc_opts = _location_options_for_pool("region")

        with Horizontal(id="sim-root"):
            with Vertical(id="sim-fight-col"):
                yield Static("── Fight Playback ──", id="sim-fight-title")
                yield ScrollableContainer(
                    Static("Run simulation to view the combat play-by-play.", id="sim-output-text"),
                    id="sim-output-log",
                    can_focus=True,
                )

            with Vertical(id="sim-side-col"):
                with ScrollableContainer(id="sim-side-scroll"):
                    yield Static("── Filters / Setup ──", classes="sim-section-header")

                    with Vertical(classes="sim-box"):
                        yield Static("Party", classes="sim-section-header")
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
                        for i in range(1, 6):
                            with Horizontal(classes="sim-row", id=f"sim-party-slot-row-{i}"):
                                yield Label(f"P{i}", classes="sim-label")
                                yield Select(
                                    char_opts,
                                    value=(char_opts[(i - 1) % len(char_opts)][1] if char_opts else "technique"),
                                    id=f"sim-party-slot-{i}",
                                    allow_blank=False,
                                )

                    with Vertical(classes="sim-box"):
                        yield Static("Hostiles", classes="sim-section-header")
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

                    yield Static("── Results + Suggestions ──", id="sim-results-title")
                    yield ScrollableContainer(
                        Static("Run simulation to view diagnostics.", id="sim-results-text"),
                        id="sim-results-log",
                        can_focus=True,
                    )

        yield Static("", id="sim-status")

    def on_mount(self) -> None:
        self._refresh_party_slot_visibility()
        self._refresh_location_options(reset_value=True)
        self._refresh_party_slot_options()

    def on_select_changed(self, event: Select.Changed) -> None:
        sid = event.select.id or ""
        if sid in {"sim-party-build", "sim-party-size"}:
            self._refresh_party_slot_visibility()
            self._refresh_party_slot_options()
        elif sid.startswith("sim-party-slot-"):
            self._refresh_party_slot_options(changed_id=sid)
        if sid == "sim-hostile-pool":
            self._refresh_location_options(reset_value=True)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "sim-run-btn":
            event.stop()
            self._run_simulation()

    def _refresh_party_slot_visibility(self) -> None:
        build_mode = self._get_select_value("sim-party-build", "generated")
        size = int(self._get_select_value("sim-party-size", "1") or 1)
        show_slots = build_mode == "roster"
        for i in range(1, 6):
            row = self.query_one(f"#sim-party-slot-row-{i}", Horizontal)
            row.display = bool(show_slots and i <= size)

    def _refresh_party_slot_options(self, changed_id: str | None = None) -> None:
        if getattr(self, "_updating_party_slots", False):
            return
        self._updating_party_slots = True
        try:
            build_mode = self._get_select_value("sim-party-build", "generated")
            if build_mode != "roster":
                return
            size = int(self._get_select_value("sim-party-size", "1") or 1)
            all_opts = list(getattr(self, "_all_char_opts", []) or _character_options())
            all_ids = [v for _, v in all_opts]

            # normalize current picks into unique assignments first
            used: set[str] = set()
            current: Dict[int, str] = {}
            for i in range(1, size + 1):
                sid = self._get_select_value(f"sim-party-slot-{i}", all_ids[0] if all_ids else "technique")
                if sid in used:
                    sid = next((x for x in all_ids if x not in used), sid)
                used.add(sid)
                current[i] = sid

            # apply per-slot option sets excluding ids used by other visible slots
            for i in range(1, size + 1):
                sel = self.query_one(f"#sim-party-slot-{i}", Select)
                reserved_by_others = {v for k, v in current.items() if k != i}
                opts = [(lbl, vid) for (lbl, vid) in all_opts if (vid not in reserved_by_others) or (vid == current[i])]
                if not opts:
                    opts = all_opts
                sel.set_options(opts)
                sel.value = current[i]
        finally:
            self._updating_party_slots = False

    def _refresh_location_options(self, *, reset_value: bool) -> None:
        pool = self._get_select_value("sim-hostile-pool", "region")
        opts = _location_options_for_pool(pool) or [("FOREST", "FOREST")]
        loc_sel = self.query_one("#sim-hostile-location", Select)
        loc_sel.set_options(opts)
        if reset_value:
            loc_sel.value = opts[0][1]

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
        self.app.call_from_thread(self._set_output, "[dim]Initialising…[/dim]")
        self.app.call_from_thread(self._set_results, "[dim]Building diagnostics…[/dim]")
        try:
            party_size = int(self._get_select_value("sim-party-size", "1"))
            payload = _execute_simulation(
                party_size=party_size,
                party_level=int(self._get_select_value("sim-party-level", "10")),
                party_build=self._get_select_value("sim-party-build", "generated"),
                party_slots=self._get_party_slots(party_size),
                hostile_pool=self._get_select_value("sim-hostile-pool", "region"),
                hostile_location=self._get_select_value("sim-hostile-location", "FOREST"),
                hostile_mob_type=self._get_select_value("sim-hostile-mobtype", "any"),
                hostile_include_boss=(self._get_select_value("sim-hostile-boss", "no") == "yes"),
                hostile_count=int(self._get_select_value("sim-hostile-count", "1")),
                hostile_level=int(self._get_select_value("sim-hostile-level", "10")),
            )
            output_lines = payload.get("output", [])
            result_lines = payload.get("results", [])
        except Exception as exc:  # noqa: BLE001
            output_lines = [f"[red]Simulation error: {rich_escape(str(exc))}[/red]"]
            result_lines = ["[yellow]No diagnostics produced due to simulation error.[/yellow]"]

        self.app.call_from_thread(self._set_output, "\n".join(output_lines))
        self.app.call_from_thread(self._set_results, "\n".join(result_lines))
        self.app.call_from_thread(self._set_status, "Done.")

    def _set_output(self, markup: str) -> None:
        try:
            self.query_one("#sim-output-text", Static).update(markup)
        except Exception:
            pass

    def _set_results(self, markup: str) -> None:
        try:
            self.query_one("#sim-results-text", Static).update(markup)
        except Exception:
            pass

    def _set_status(self, text: str) -> None:
        try:
            self.query_one("#sim-status", Static).update(f"[dim]{rich_escape(text)}[/dim]")
        except Exception:
            pass


def _execute_simulation(
    *,
    party_size: int,
    party_level: int,
    party_build: str,
    party_slots: List[str],
    hostile_pool: str,
    hostile_location: str,
    hostile_mob_type: str,
    hostile_include_boss: bool,
    hostile_count: int,
    hostile_level: int,
) -> Dict[str, List[str]]:
    from combat_balancing_simulation.combat_simulator import CombatSimulation  # noqa: PLC0415
    from combat_balancing_simulation.player_generator import generate_player  # noqa: PLC0415
    from combat_balancing_simulation.run_hostile_generator import (  # noqa: PLC0415
        _estimate_player_baseline_power,
        _hostile_to_patch,
        pick_hostiles_from_filters,
    )
    from game.objects.player import generate_player_from_attainable_character_seed  # noqa: PLC0415
    from game.objects.player_game import PlayerGame  # noqa: PLC0415
    import game.constants as const  # noqa: PLC0415

    focus_cycle = ["technique", "spirit", "magic", "tech", "skill"]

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

        player = None
        if build_mode == "roster" and selected:
            if selected in roster_map:
                seed = dict(roster_map[selected])
                seed["level"] = int(party_level)
                player = generate_player_from_attainable_character_seed(seed)
            if player is None:
                focus = class_map.get(selected) or (selected if selected in focus_cycle else focus_cycle[i % len(focus_cycle)])
                player = generate_player(
                    name=f"P{i + 1}_{selected[:3].title()}",
                    focus=focus,
                    target_level=party_level,
                    player_game=pg,
                    seed=1337 + i,
                )
                if selected not in focus_cycle:
                    player.npc_id = selected
        else:
            focus = focus_cycle[i % len(focus_cycle)]
            player = generate_player(
                name=f"P{i + 1}_{focus[:3].title()}",
                focus=focus,
                target_level=party_level,
                player_game=pg,
                seed=1337 + i,
            )

        if player is None:
            continue
        players.append(player)
        pg.add_character(player)

    region = city = dungeon = None
    loc = str(hostile_location or "").strip()
    pool = str(hostile_pool or "region").lower()
    if pool == "city":
        city = loc.lower()
    elif pool == "dungeon":
        dungeon = loc.lower()
    else:
        region = loc.upper()

    selected_hostiles = pick_hostiles_from_filters(
        count=max(1, hostile_count),
        region=region,
        city=city,
        dungeon=dungeon,
        level=hostile_level,
        include_boss=bool(hostile_include_boss),
        seed=7331,
        mob_type=hostile_mob_type,
    )

    if not selected_hostiles:
        return {
            "output": [
                f"[yellow]No hostiles found for pool={pool!r}, location={rich_escape(loc)!r}, "
                f"level={hostile_level}, include_boss={hostile_include_boss}, mob_type={hostile_mob_type}.[/yellow]"
            ],
            "results": ["[yellow]No diagnostics available.[/yellow]"],
        }

    hostiles = [h for _, _, h in selected_hostiles]
    sim = CombatSimulation(pg, hostiles)

    output_lines: List[str] = []
    results_lines: List[str] = []

    party_names = ", ".join(rich_escape(p.name) for p in players)
    hostile_names = ", ".join(rich_escape(h.name) for h in hostiles)
    output_lines.append("[bold]Circumstance[/bold]")
    output_lines.append(
        f"[bold]Party   :[/bold] {party_names}  (Lv.{party_level} build={party_build})"
    )
    output_lines.append(
        f"[bold]Hostiles:[/bold] {hostile_names}  (pool={pool} location={rich_escape(loc)} mob={hostile_mob_type} Lv.{hostile_level} boss={hostile_include_boss})"
    )
    output_lines.append("")
    output_lines.append("[bold]Simulator Output[/bold]")

    max_rounds = 350
    round_num = 0
    while round_num < max_rounds:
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
        output_lines.append(f"  [cyan]T{round_num:>3}[/cyan]  {msg}")

    players_alive = sim.is_player_annhilation()
    hostiles_alive = sim.is_hostile_annhilation()
    output_lines.append("")
    if players_alive and not hostiles_alive:
        outcome = "PARTY WINS"
        output_lines.append("[green bold]Result: PARTY WINS[/green bold]")
    elif hostiles_alive and not players_alive:
        outcome = "PARTY WIPED"
        output_lines.append("[red bold]Result: PARTY WIPED[/red bold]")
    elif round_num >= max_rounds:
        outcome = "MAX ROUNDS REACHED"
        output_lines.append("[yellow]Result: MAX ROUNDS REACHED (draw)[/yellow]")
    else:
        outcome = "COMBAT ENDED"
        output_lines.append("[dim]Result: Combat ended[/dim]")
    output_lines.append(f"[dim]Rounds: {round_num}[/dim]")

    player_baseline = _estimate_player_baseline_power(level=int(party_level), seed=101)
    results_lines.append("[bold]Results[/bold]")
    results_lines.append(f"Outcome: [bold]{outcome}[/bold]")
    results_lines.append(f"Rounds : {round_num}")
    results_lines.append(f"Player baseline score (Lv.{party_level}): {player_baseline:.2f}")
    results_lines.append("")

    diagnostics = [
        _hostile_to_patch(seed=s, hostile=h, source_key=rk, player_baseline=player_baseline)
        for rk, s, h in selected_hostiles
    ]

    in_band = 0
    low_count = 0
    high_count = 0
    ratios: List[float] = []

    results_lines.append("[bold]Suggestions[/bold]")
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

        results_lines.append(
            f"• {rich_escape(str(d.get('name') or d.get('seed_id') or 'hostile'))} [{d.get('rarity')}] "
            f"ratio={ratio:.3f} target={lo:.2f}-{hi:.2f} => {status}"
        )
        for suggestion in (dg.get("suggestions") or []):
            results_lines.append(f"    - {rich_escape(str(suggestion))}")

    results_lines.append("")
    avg_ratio = (sum(ratios) / len(ratios)) if ratios else 0.0
    results_lines.append("[bold]Empirical summary[/bold]")
    results_lines.append(f"Hostiles sampled: {len(diagnostics)}")
    results_lines.append(f"Average ratio   : {avg_ratio:.3f}")
    results_lines.append(f"In-band         : {in_band}")
    results_lines.append(f"Under target    : {low_count}")
    results_lines.append(f"Over target     : {high_count}")

    return {"output": output_lines, "results": results_lines}