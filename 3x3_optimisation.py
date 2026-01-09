from itertools import combinations
from typing import Dict, Tuple, List, Any, Optional

# config

# 10 objects: each has A, B, C (numbers) + D (blank/Yes/No) which is a conditional constraint
objects = [
    {"name": "obj1",  "A": 0,  "B": 0,  "C": 0,  "D": ""},
    {"name": "obj2",  "A": 6,  "B": 7,  "C": 9,  "D": ""},
    {"name": "obj3",  "A": 10,  "B": 8,  "C": 6,  "D": ""},
    {"name": "obj4",  "A": 1,  "B": 5,  "C": 10,  "D": ""},
    {"name": "obj5",  "A": 1,  "B": 6,  "C": 10,  "D": ""},
    {"name": "obj6",  "A": 3, "B": 10, "C": 5, "D": ""},
    {"name": "obj7",  "A": 7, "B": 1,  "C": 5,  "D": ""},
    {"name": "obj8",  "A": 4,  "B": 2,  "C": 2,  "D": ""},
    {"name": "obj9",  "A": 1,  "B": 1,  "C": 10, "D": ""},
    {"name": "obj10", "A": 3, "B": 6,  "C": 8,  "D": ""},
]

# Target ranges (inclusive) which you can change to as needed
ranges = {
    "A": (0, 0),
    "B": (0, 0),
    "C": (0, 0),
}

# How many to choose per combo, and how many top results to print
choose_k = 3
top_n = 5

# Trait rules (D): blank/Yes/No supported
# trait_mode:
#   - "ignore"  => D does NOT affect ranking (but we still show if combo is OK/Not OK)
#   - "penalty" => D adds penalty to score (still AFTER inside_count priority)
#   - "filter"  => combos that violate D rules are removed entirely
trait_mode = "ignore"   # <-- change to "penalty" or "filter" if you want

require_desired = True      # must have at least one "Yes" in the selected group
forbid_undesired = True     # cannot have any "No" in the selected group
trait_penalty_per_violation = 1.0   # only used if trait_mode == "penalty"

# End of config / input and parameters



def norm_yes_no(x: Any) -> Optional[str]:
    """Normalize trait values to 'Yes'/'No'/None (blank)."""
    if x is None:
        return None
    if isinstance(x, bool):
        return "Yes" if x else "No"
    s = str(x).strip().lower()
    if s in ("", "none", "null"):
        return None
    if s in ("yes", "y", "true", "1"):
        return "Yes"
    if s in ("no", "n", "false", "0"):
        return "No"
    return str(x).strip()


def clamp_distance(x: float, lo: float, hi: float) -> float:
    """Distance to nearest boundary if outside range, else 0."""
    if lo <= x <= hi:
        return 0.0
    return (lo - x) if x < lo else (x - hi)


def normalized_distance(x: float, lo: float, hi: float) -> float:
    """Distance normalized by range width (so A/B/C are comparable)."""
    width = max(hi - lo, 1e-9)
    return clamp_distance(x, lo, hi) / width


def validate_inputs(objs: List[Dict[str, Any]], rng: Dict[str, Tuple[float, float]]) -> None:
    keys = list(rng.keys())
    for i, o in enumerate(objs, 1):
        if "name" not in o:
            raise ValueError(f"Object #{i} is missing 'name'.")
        for k in keys:
            if k not in o:
                raise ValueError(f"{o.get('name', f'obj#{i}')} is missing '{k}'.")
            if not isinstance(o[k], (int, float)):
                raise ValueError(f"{o['name']} -> {k} must be a number.")
    for k, (lo, hi) in rng.items():
        if lo > hi:
            raise ValueError(f"Range for {k} is invalid: ({lo}, {hi})")


def avg_numeric(combo: List[Dict[str, Any]], keys: List[str]) -> Dict[str, float]:
    return {k: sum(o[k] for o in combo) / len(combo) for k in keys}


def trait_status(combo: List[Dict[str, Any]]) -> Dict[str, Any]:
    vals = [norm_yes_no(o.get("D")) for o in combo]
    has_yes = any(v == "Yes" for v in vals)
    has_no = any(v == "No" for v in vals)

    missing_desired = (require_desired and not has_yes)
    has_undesired = (forbid_undesired and has_no)
    ok = (not missing_desired) and (not has_undesired)

    violations = int(missing_desired) + int(has_undesired)
    penalty = trait_penalty_per_violation * violations if trait_mode == "penalty" else 0.0

    return {
        "vals": vals,
        "ok": ok,
        "missing_desired": missing_desired,
        "has_undesired": has_undesired,
        "violations": violations,
        "penalty": penalty,
    }


def evaluate_combo(combo: List[Dict[str, Any]]) -> Dict[str, Any]:
    keys = list(ranges.keys())
    avg = avg_numeric(combo, keys)

    inside = {}
    dist_each = {}
    inside_count = 0
    dist_sum = 0.0

    for k in keys:
        lo, hi = ranges[k]
        inside[k] = (lo <= avg[k] <= hi)
        if inside[k]:
            inside_count += 1

        d = normalized_distance(avg[k], lo, hi)
        dist_each[k] = d
        dist_sum += d

    t = trait_status(combo)

    # If filtering by trait, drop violating combos
    if trait_mode == "filter" and not t["ok"]:
        return {"drop": True}

    sort_cost = dist_sum + t["penalty"]

    return {
        "drop": False,
        "combo": combo,
        "avg": avg,
        "inside": inside,
        "inside_count": inside_count,
        "dist_each": dist_each,
        "dist_sum": dist_sum,
        "trait": t,
        "sort_key_inside_first": (-inside_count, sort_cost, t["violations"]),
        "sort_key_closest_overall": (sort_cost, -inside_count, t["violations"]),
        "sort_cost": sort_cost,
    }


def pick_top(objs: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    all_evals = []
    for combo in combinations(objs, choose_k):
        e = evaluate_combo(list(combo))
        if not e.get("drop"):
            all_evals.append(e)

    inside_first = sorted(all_evals, key=lambda r: r["sort_key_inside_first"])[:top_n]
    closest_overall = sorted(all_evals, key=lambda r: r["sort_key_closest_overall"])[:top_n]

    return {
        "inside_first": inside_first,
        "closest_overall": closest_overall,
    }


def fmt_inside_flags(inside: Dict[str, bool]) -> str:
    parts = []
    for k in ranges.keys():
        parts.append(f"{k}{'✔' if inside[k] else '✘'}")
    return " ".join(parts)


def print_block(title: str, rows: List[Dict[str, Any]]) -> None:
    print("\n" + title)
    print("-" * len(title))

    if not rows:
        print("Ingen kombinasjoner (sjekk trait_mode/rules).")
        return

    for i, r in enumerate(rows, 1):
        names = [o["name"] for o in r["combo"]]
        avg = r["avg"]
        inside_flags = fmt_inside_flags(r["inside"])

        trait_ok = "Yes" if r["trait"]["ok"] else "No"
        trait_note = f"missing_yes={r['trait']['missing_desired']}, has_no={r['trait']['has_undesired']}"

        print(f"{i}) {names}")
        print(f"   Avg: " + ", ".join([f"{k}={avg[k]:.2f}" for k in ranges.keys()]))
        print(f"   Inside: {inside_flags}   ({r['inside_count']}/{len(ranges)})")
        print(f"   Dist sum: {r['dist_sum']:.4f}   + trait_pen: {r['trait']['penalty']:.2f}   => cost: {r['sort_cost']:.4f}")
        print(f"   Trait OK: {trait_ok}   ({trait_note})\n")


if __name__ == "__main__":
    validate_inputs(objects, ranges)

    res = pick_top(objects)

    print(f"\ntrait_mode = {trait_mode!r}  |  require_desired={require_desired}  forbid_undesired={forbid_undesired}\n")

    # 1) What you expected: "flest innenfor først"
    print_block("TOPP (Inside-first: flest innenfor range først)", res["inside_first"])

    # 2) Optional: purely closest overall (useful sometimes)
    print_block("TOPP (Closest-overall: nærmest totalt)", res["closest_overall"])

    # Copy/paste friendly
    only_names = [tuple(o["name"] for o in r["combo"]) for r in res["inside_first"]]
    print("Copy/paste (inside-first):", only_names)
