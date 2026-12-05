#!/usr/bin/env python3
"""Run hostile generation for combat balancing diagnostics and JSON export.

Usage examples:
  python -m old.combat_balancing_simulation.run_hostile_generator --region DESERT
  python -m old.combat_balancing_simulation.run_hostile_generator --city forest_small_city --dump-json .\\hostile_defs.json
  python -m old.combat_balancing_simulation.run_hostile_generator --dungeon grand_mausoleum --include-boss --dump-json .\\gm_defs.json
"""
import argparse
import json
import random
import os
import sys
from typing import List, Dict, Any, Optional, Tuple

_THIS_DIR = os.path.dirname(__file__)
_OLD_DIR = os.path.dirname(_THIS_DIR)
if _OLD_DIR not in sys.path:
    sys.path.insert(0, _OLD_DIR)

import game.constants as const
from game.constants import CHARACTER_CLASS_MAP
from game.objects.player_game import PlayerGame
from combat_balancing_simulation.player_generator import generate_player
from combat_balancing_simulation.hostile_seed_engine import (
    gather_all_seeds,
    region_key_to_region_name,
    generate_hostile_from_legacy_seed,
)
from combat_balancing_simulation.hostile_details_screen import format_hostile_summary

RARITY_POWER_TARGETS: Dict[str, Tuple[float, float]] = {
    "common": (0.55, 0.70),
    "uncommon": (0.72, 0.90),
    "rare": (0.90, 1.15),
    "superrare": (1.70, 2.30),
    "notfound": (5.00, 1000.00),
}

MOB_TYPE_PROFILES: Dict[str, Dict[str, int]] = {
    "any": {},
    "scout_squad": {"common": 5},
    "raiding_party": {"uncommon": 2, "common": 2},
    "bruiser_squad": {"rare": 1, "uncommon": 1, "common": 2},
    "mob_squad": {"rare": 2, "uncommon": 2},
    "delta_squad": {"rare": 3},
    "mega_boss_battle": {"superrare": 1, "uncommon": 2},
}


def _collect_seed_sources(include_boss: bool = False) -> List[Tuple[str, Dict[str, Any]]]:
    out: List[Tuple[str, Dict[str, Any]]] = []

    # Region + city random pools
    out.extend(gather_all_seeds())

    # Dungeon pools
    for ds in (getattr(const, "DUNGEON_SETTINGS", None) or []):
        if not isinstance(ds, dict):
            continue
        did = str(ds.get("dungeon_id") or ds.get("display_name") or "unknown_dungeon")
        for s in (ds.get("hostile_seeds") or []):
            if isinstance(s, dict):
                out.append((f"DUNGEON::{did}::hostile", s))
        if include_boss:
            for s in (ds.get("boss_hostiles") or []):
                if isinstance(s, dict):
                    out.append((f"DUNGEON::{did}::boss", s))

    # Optional world boss hostiles
    if include_boss:
        for s in (getattr(const, "WORLD_HOSTILES", None) or []):
            if isinstance(s, dict):
                out.append(("WORLD::boss_hostiles", s))

    return out


def _location_match(source_key: str, seed: Dict[str, Any], region: Optional[str], city: Optional[str], dungeon: Optional[str]) -> bool:
    src = str(source_key or "").lower()
    if dungeon:
        did = str(dungeon).strip().lower()
        return f"dungeon::{did}::" in src

    if city:
        c = str(city).strip().lower()
        # support names like forest_small_city or source attr names containing that token
        return c in src

    if region:
        r = str(region).strip().upper()
        if "::" in source_key:
            # dungeon/world style key, region filter doesn't apply
            return False
        return region_key_to_region_name(source_key) == r

    return True


def _entity_power_score(ent: object) -> float:
    hp = float(getattr(ent, "max_hp", 0) or 0)
    ap = float(getattr(ent, "max_ap", 0) or 0)
    s = float(getattr(ent, "get_modified_strength", lambda: getattr(ent, "strength", 0))() or 0)
    d = float(getattr(ent, "get_modified_dexterity", lambda: getattr(ent, "dexterity", 0))() or 0)
    c = float(getattr(ent, "get_modified_constitution", lambda: getattr(ent, "constitution", 0))() or 0)
    i = float(getattr(ent, "get_modified_intelligence", lambda: getattr(ent, "intelligence", 0))() or 0)

    # basic attack projection
    weapon = getattr(ent, "equipped_weapon", None)
    weapon_dmg = float(getattr(weapon, "damage", 0) or 0)
    basic_dmg = max(1.0, s + weapon_dmg + float(getattr(ent, "level", 1) or 1))

    # ability projection: take best available ability power
    best_ability = 0.0
    for ab in (getattr(ent, "abilities", None) or []):
        try:
            best_ability = max(best_ability, float(ab.compute_power_with_owner(ent) or 0.0))
        except Exception:
            continue

    offense = max(basic_dmg, best_ability)
    survivability = (hp * 0.12) + (ap * 0.25) + (c * 1.3)
    utility = (d * 0.8) + (i * 0.6)
    return offense + survivability + utility


def _estimate_player_baseline_power(level: int, seed: Optional[int] = None) -> float:
    rng = random.Random(seed)
    classes = list(CHARACTER_CLASS_MAP.keys())
    if not classes:
        return 1.0
    pg = PlayerGame()
    vals: List[float] = []
    for idx, cls in enumerate(classes):
        p = generate_player(
            name=f"Baseline-{cls}",
            focus=cls,
            target_level=int(level),
            seed=rng.randint(0, 2**31 - 1) + idx,
            player_game=pg,
        )
        vals.append(_entity_power_score(p))
    return max(1.0, sum(vals) / max(1, len(vals)))


def _hostile_to_patch(seed: Dict[str, Any], hostile: object, source_key: str, player_baseline: float) -> Dict[str, Any]:
    rarity = str(seed.get("rarity") or getattr(hostile, "rarity", "common") or "common").lower()
    low, high = RARITY_POWER_TARGETS.get(rarity, (0.8, 1.2))

    score = _entity_power_score(hostile)
    ratio = float(score) / float(player_baseline or 1.0)

    suggestions: List[str] = []
    if ratio < low:
        suggestions.append("Under target power: raise primary class-weighted stats and/or add one on-theme ability.")
    elif ratio > high:
        if rarity == "notfound":
            suggestions.append("Over target for practical combat: convert excess power budget into HP/AP rather than damage stats.")
        else:
            suggestions.append("Over target power: reduce offensive stats or lower high-impact ability power/AP efficiency.")

    if getattr(hostile, "abilities", None):
        max_ab = 0.0
        for ab in hostile.abilities:
            try:
                max_ab = max(max_ab, float(ab.compute_power_with_owner(hostile) or 0.0))
            except Exception:
                continue
        if max_ab <= 0:
            suggestions.append("Ability hole: seeded abilities exist but computed impact is 0; validate requirements and base_power.")
    elif rarity != "common":
        suggestions.append("Ability hole: non-common hostile has no usable seeded abilities.")

    return {
        "source": source_key,
        "seed_id": seed.get("id"),
        "name": seed.get("name"),
        "rarity": rarity,
        "min_spawn_level": int(seed.get("min_spawn_level", getattr(hostile, "level", 1)) or 1),
        "player_abilities": list(seed.get("player_abilities") or []),
        "weaknesses": list(seed.get("weaknesses") or []),
        "resistances": list(seed.get("resistances") or []),
        "immunities": list(seed.get("immunities") or []),
        "stat_seed": {
            "base_str": seed.get("base_str"),
            "base_dex": seed.get("base_dex"),
            "base_con": seed.get("base_con"),
            "base_int": seed.get("base_int"),
            "str_per_level": seed.get("str_per_level"),
            "dex_per_level": seed.get("dex_per_level"),
            "con_per_level": seed.get("con_per_level"),
            "int_per_level": seed.get("int_per_level"),
            "base_hp": seed.get("base_hp"),
            "base_ap": seed.get("base_ap"),
            "base_xp": seed.get("base_xp"),
        },
        "simulated_entity": {
            "level": int(getattr(hostile, "level", 1) or 1),
            "strength": int(getattr(hostile, "strength", 1) or 1),
            "dexterity": int(getattr(hostile, "dexterity", 1) or 1),
            "constitution": int(getattr(hostile, "constitution", 1) or 1),
            "intelligence": int(getattr(hostile, "intelligence", 1) or 1),
            "max_hp": int(getattr(hostile, "max_hp", 1) or 1),
            "max_ap": int(getattr(hostile, "max_ap", 1) or 1),
            "defense": int(getattr(hostile, "defense", 0) or 0),
        },
        "diagnostics": {
            "hostile_power_score": round(score, 3),
            "player_baseline_score": round(float(player_baseline), 3),
            "power_ratio_vs_player": round(ratio, 4),
            "target_ratio_low": low,
            "target_ratio_high": high,
            "suggestions": suggestions,
        },
    }


def _pick_with_mob_type(
    candidates: List[Tuple[str, Dict[str, Any]]],
    mob_type: Optional[str],
    count: int,
    rng: random.Random,
) -> List[Tuple[str, Dict[str, Any]]]:
    mtype = str(mob_type or "any").strip().lower()
    profile = MOB_TYPE_PROFILES.get(mtype) or {}
    if not profile:
        return rng.sample(candidates, min(count, len(candidates)))

    by_rarity: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {}
    for rk, s in candidates:
        rr = str(s.get("rarity", "common") or "common").lower()
        by_rarity.setdefault(rr, []).append((rk, s))

    picked: List[Tuple[str, Dict[str, Any]]] = []
    for rarity, qty in profile.items():
        pool = by_rarity.get(rarity, [])
        if not pool:
            continue
        for _ in range(max(0, int(qty))):
            picked.append(rng.choice(pool))

    if not picked:
        return rng.sample(candidates, min(count, len(candidates)))

    while len(picked) < min(count, len(candidates)):
        picked.append(rng.choice(candidates))

    return picked[: min(count, len(candidates))]


def pick_hostiles_from_filters(
    count: int = 4,
    region: Optional[str] = None,
    city: Optional[str] = None,
    dungeon: Optional[str] = None,
    seed: Optional[int] = None,
    level: int = 10,
    include_boss: bool = False,
    mob_type: Optional[str] = None,
) -> List[Tuple[str, Dict[str, Any], Any]]:
    all_sources = _collect_seed_sources(include_boss=include_boss)
    filtered = [
        (rk, s) for rk, s in all_sources
        if _location_match(rk, s, region=region, city=city, dungeon=dungeon)
    ]

    if not filtered:
        return []

    rng = random.Random(seed)
    picked = _pick_with_mob_type(filtered, mob_type=mob_type, count=count, rng=rng)
    out: List[Tuple[str, Dict[str, Any], Any]] = []
    for rk, seed_dict in picked:
        lvl = int(level or seed_dict.get("min_spawn_level", 1) or 1)
        hostile = generate_hostile_from_legacy_seed(seed_dict, lvl, retain_abilities=True)
        out.append((rk, seed_dict, hostile))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate hostiles and export definitive JSON + diagnostics")
    parser.add_argument("--seed", type=int, default=None, help="Random seed (int)")
    parser.add_argument("--count", type=int, default=5, help="Number of hostiles to generate")
    parser.add_argument("--level", type=int, default=10, help="Target hostile level")

    # Location filters
    parser.add_argument("--region", default=None, help="Region id (e.g. DESERT)")
    parser.add_argument("--city", default=None, help="City key (e.g. forest_small_city)")
    parser.add_argument("--dungeon", default=None, help="Dungeon id from DUNGEON_SETTINGS")
    parser.add_argument("--include-boss", action="store_true", default=False, help="Include boss_hostiles/world boss hostiles in source pool")
    parser.add_argument("--mob-type", default="any", choices=sorted(MOB_TYPE_PROFILES.keys()), help="Mob formation profile for hostile rarity mix")

    # Output
    parser.add_argument("--dump-json", default=None, help="Path to write definitive hostile JSON objects")

    args = parser.parse_args()

    selected = pick_hostiles_from_filters(
        count=args.count,
        region=args.region,
        city=args.city,
        dungeon=args.dungeon,
        seed=args.seed,
        level=args.level,
        include_boss=args.include_boss,
        mob_type=args.mob_type,
    )

    if not selected:
        print("No hostiles available for the selected filters")
        return

    hostiles = [h for _, _, h in selected]

    box_width = 60
    all_boxes = [format_hostile_summary(h, box_width) for h in hostiles]
    max_lines = max(len(b) for b in all_boxes)
    for b in all_boxes:
        while len(b) < max_lines:
            b.append(' ' * box_width)
    for i in range(max_lines):
        row = ' '.join(b[i] for b in all_boxes)
        print(row)

    player_baseline = _estimate_player_baseline_power(level=int(args.level), seed=args.seed)
    payload = {
        "meta": {
            "level": int(args.level),
            "count": len(selected),
            "seed": args.seed,
            "region": args.region,
            "city": args.city,
            "dungeon": args.dungeon,
            "include_boss": bool(args.include_boss),
            "mob_type": args.mob_type,
        },
        "hostiles": [
            _hostile_to_patch(seed=s, hostile=h, source_key=rk, player_baseline=player_baseline)
            for rk, s, h in selected
        ],
    }

    if args.dump_json:
        with open(args.dump_json, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        print(f"\nWrote hostile definitions + diagnostics to {args.dump_json}")


if __name__ == '__main__':
    main()
