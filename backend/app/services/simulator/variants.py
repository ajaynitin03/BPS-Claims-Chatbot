"""Gives every attempt its own names, numbers and addresses, so a trainee cannot memorise one case.

The answer key stays the same: this only swaps the data a scenario is built from. Every value is changed in one
pass, so the member number on the document, in the member account, in the worklist and in the expected answer
always agree. Seed 0 means "the data exactly as written in the answer key".
"""
from __future__ import annotations

import random
import re

STREETS = ["Maple Street", "Oak Avenue", "Birch Road", "Willow Drive", "Elm Court", "Pine Boulevard", "Cedar Way",
           "Lakeview Terrace", "Sunset Drive", "Hillcrest Road", "River Street", "Meadow Lane"]
CITIES = ["Springfield", "Fairview", "Riverton", "Lakewood", "Greenville", "Ashland", "Brookfield", "Clayton",
          "Oakdale", "Millbrook", "Hartley", "Kingsport"]
NAMES = ["Rivera, Maria", "Chen, David", "Okafor, Grace", "Patel, Arjun", "Novak, Elena", "Brooks, Samuel",
         "Haddad, Layla", "Moreno, Carlos", "Fischer, Anna", "Tanaka, Kenji", "Reyes, Daniela", "Walsh, Peter"]
FIRE_DEPTS = ["Station {n}", "Engine Company {n}", "Volunteer Station {n}", "Central Station {n}"]
CONSTRUCTION = ["Brick", "Wood frame", "Stucco", "Vinyl siding", "Stone veneer"]


def _swap_digits(number: str, rng: random.Random) -> str:
    """The same number with two neighbouring digits swapped: the mistake a scanner or a tired eye makes."""
    options = [i for i in range(len(number) - 1) if number[i] != number[i + 1]]
    i = rng.choice(options)
    return number[:i] + number[i + 1] + number[i] + number[i + 2:]


def _nudge(number: str, rng: random.Random) -> str:
    """The same number with one digit changed."""
    i = rng.randrange(len(number))
    new = rng.choice([d for d in "0123456789" if d != number[i] and not (i == 0 and d == "0")])
    return number[:i] + new + number[i + 1:]


def _digits(rng: random.Random, n: int) -> str:
    return str(rng.randint(10 ** (n - 1), 10 ** n - 1))


def _street_line(rng: random.Random) -> str:
    return f"{rng.randint(10, 999)} {rng.choice(STREETS)}"


def _replace_everywhere(node, mapping: dict[str, str]):  # noqa: ANN001, ANN202
    """Swaps every key of `mapping` found in any string, in one pass, so a new value is never changed again."""
    if not mapping:
        return node
    pattern = re.compile("|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)))
    sub = lambda text: pattern.sub(lambda m: mapping[m.group(0)], text)  # noqa: E731

    def walk(x):  # noqa: ANN001, ANN202
        if isinstance(x, str):
            return sub(x)
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x
    return walk(node)


def _lookalike_rows(rows: list[dict], member: str, case_no: str, rng: random.Random) -> list[dict]:
    """The other rows on the worklist look like the trainee's: nearby case numbers and member numbers."""
    out, used = [], {case_no}
    for row in rows:
        row = dict(row)
        if row["case_no"] != case_no:
            for _ in range(20):
                candidate = _nudge(case_no, rng) if rng.random() < 0.7 else _swap_digits(case_no, rng)
                if candidate not in used:
                    break
            used.add(candidate)
            row["case_no"] = candidate
            if row["member_no"] != member:
                row["member_no"] = _nudge(member, rng) if rng.random() < 0.7 else _swap_digits(member, rng)
        out.append(row)
    # One more trap: the same member, a case number one digit off, handled by someone else.
    first = next((r for r in out if r["case_no"] == case_no), None)
    if first:
        trap = dict(first)
        for _ in range(20):
            trap["case_no"] = _swap_digits(case_no, rng)
            if trap["case_no"] not in used:
                break
        used.add(trap["case_no"])
        trap.update(assigned_to="Another processor", status="In progress")
        out.insert(rng.randrange(len(out) + 1), trap)
    return out


def apply(data: dict, seed: int, keep_member: bool = False) -> dict:
    """`data` is a scenario's merged public/hidden data. Returns a new copy with this seed's values.

    keep_member keeps the member's name, age and years with us: a story is about one particular person."""
    if not seed:
        return data
    rng = random.Random(seed)
    public, hidden = data.get("public", {}), data.get("hidden", {})
    member = str(public["member"]["number"])
    new_member = _digits(rng, len(member))
    case_no = str(hidden["case_no"])
    new_case = _digits(rng, len(case_no))
    mapping = {member: new_member, case_no: new_case}

    doc_member = str(public["document"]["member_no"])
    if doc_member != member:  # the "member number does not match" cases
        mapping[doc_member] = _swap_digits(new_member, rng)

    addresses = public["addresses"]
    line1, city, zip_code = addresses["policy"]["line1"], addresses["policy"]["city"], str(addresses["policy"]["zip"])
    new_line, new_city, new_zip = _street_line(rng), rng.choice(CITIES), _digits(rng, 5)
    mapping.update({line1: new_line, city: new_city, zip_code: new_zip})
    physical = addresses["physical"]
    if physical["line1"] != line1:  # the "address does not match" cases
        mapping[physical["line1"]] = _street_line(rng)
        if physical["city"] != city:
            mapping[physical["city"]] = rng.choice([c for c in CITIES if c != new_city])
        if str(physical["zip"]) != zip_code:
            mapping[str(physical["zip"])] = _digits(rng, 5)

    if not keep_member:
        mapping[str(public["member"]["name"])] = rng.choice(NAMES)
    mapping[str(public["document"]["policy_no"])] = f"{rng.randint(10, 99)}{rng.choice('ABCDEFGHJKLMNPRSTUVWXYZ')}"
    ticket = hidden.get("ticket", {}).get("ticket_no")
    if ticket:
        mapping[ticket] = "INC00" + _digits(rng, 5)
    code = hidden.get("error", {}).get("code")
    if code:
        mapping[code] = f"ERR-{rng.randint(1000, 9999)}"
    mapping = {k: v for k, v in mapping.items() if k}

    data = _replace_everywhere(data, mapping)
    public, hidden = data["public"], data["hidden"]

    # Values that appear once and do not need a search-and-replace.
    n = rng.randint(2, 19)
    dept = rng.choice(FIRE_DEPTS).format(n=n)
    hidden["iso"] = {"fire_department": f"{new_city} Fire Dept {dept}",
                     "fire_department_distance": f"{rng.randint(5, 95) / 10:.1f}",
                     "modified_protection_class": str(rng.randint(1, 9))}
    public["document"]["other_details"] = {"home_exterior_construction": rng.choice(CONSTRUCTION),
                                           "no_of_families": str(rng.choice([1, 1, 1, 2, 3]))}
    if not keep_member:
        public["member"]["age"] = rng.randint(24, 78)
        public["member"]["partnership_years"] = rng.randint(1, 25)
    if "rescan" in hidden:
        hidden["rescan"]["document_member_no"] = new_member
    public["worklist"]["rows"] = _lookalike_rows(public["worklist"]["rows"], new_member, new_case, rng)
    return data
