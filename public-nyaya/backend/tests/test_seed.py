"""Seed generator: determinism, counts, referential integrity, case-number format."""

from __future__ import annotations

import re

from app.seed.generator import generate

CASE_NUMBER_RE = re.compile(r"^91-[A-Z]{2}-(CIV|CRI)-\d{6}-\d{4}-[A-Z0-9-]+$")


def test_same_seed_same_output():
    a = generate(users=10, lawyers=5, cases=8, documents=20, seed=42)
    b = generate(users=10, lawyers=5, cases=8, documents=20, seed=42)
    assert a == b


def test_different_seed_different_output():
    a = generate(users=10, lawyers=5, cases=8, documents=20, seed=42)
    b = generate(users=10, lawyers=5, cases=8, documents=20, seed=43)
    assert a != b


def test_counts_respected():
    data = generate(users=7, lawyers=3, cases=5, documents=11, seed=1)
    assert len(data["users"]) == 7
    assert len(data["lawyers"]) == 3
    assert len(data["cases"]) == 5
    assert len(data["documents"]) == 11


def test_case_numbers_match_spec_format():
    data = generate(users=12, lawyers=4, cases=20, documents=10, seed=7)
    numbers = [c["case_number"] for c in data["cases"]]
    assert len(set(numbers)) == len(numbers), "case numbers must be unique"
    for number in numbers:
        assert CASE_NUMBER_RE.match(number), number
        assert len(number) <= 62, number


def test_sequence_per_day_state_division():
    """Same (day, state, division) => monotonically increasing 4-digit sequence."""
    data = generate(users=15, lawyers=5, cases=40, documents=10, seed=99)
    groups: dict[str, list[int]] = {}
    for case in data["cases"]:
        parts = case["case_number"].split("-")
        key = f"{parts[1]}-{parts[2]}-{parts[3]}"
        groups.setdefault(key, []).append(int(parts[4]))
    for seqs in groups.values():
        assert seqs == sorted(seqs)
        assert len(set(seqs)) == len(seqs)


def test_referential_integrity():
    data = generate(users=10, lawyers=5, cases=8, documents=20, seed=5)
    user_ids = {u["id"] for u in data["users"]}
    case_ids = {c["id"] for c in data["cases"]}
    for lawyer in data["lawyers"]:
        assert lawyer["user_id"] in user_ids
    for case in data["cases"]:
        assert case["user_id"] in user_ids
    for doc in data["documents"]:
        assert doc["case_id"] in case_ids
