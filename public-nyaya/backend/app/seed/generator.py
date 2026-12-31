"""Synthetic seed generator — pure, deterministic, no DB access.

Produces JSON-serialisable dicts for users, lawyers, cases, and documents.
Same seed + same counts => byte-identical output (verified by tests).
Case numbers follow the §32 format: 91-SS-D-YYMMDD-CCCC-NAME.
"""

from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from datetime import date, timedelta

# Gazetteer subset (launch focus: Tamil Nadu + a few neighbouring states).
STATES: list[tuple[str, str, list[str]]] = [
    ("TN", "Tamil Nadu", ["Chennai", "Coimbatore", "Madurai", "Salem"]),
    ("KL", "Kerala", ["Kochi", "Thiruvananthapuram", "Kozhikode"]),
    ("KA", "Karnataka", ["Bengaluru", "Mysuru", "Mangaluru"]),
    ("DL", "Delhi", ["New Delhi"]),
    ("MH", "Maharashtra", ["Mumbai", "Pune", "Nagpur"]),
]

CATEGORIES = ["family", "labour", "consumer"]
DIVISION_CODES = {"civil": "CIV", "criminal": "CRI"}
COURTS = [
    ("TN", "Chennai District Court", "magistrate"),
    ("TN", "Chennai Sessions Court", "sessions"),
    ("TN", "High Court of Tamil Nadu", "high_court"),
    ("KA", "Bengaluru District Court", "magistrate"),
    ("KA", "High Court of Karnataka", "high_court"),
    ("DL", "Delhi District Court", "magistrate"),
    ("MH", "Mumbai District Court", "magistrate"),
    ("MH", "Bombay High Court", "high_court"),
]

FIRST_NAMES = [
    "Arun", "Meena", "Karthik", "Lakshmi", "Vijay", "Priya", "Suresh", "Anitha",
    "Ravi", "Deepa", "Manoj", "Kavitha", "Arjun", "Sowmya", "Nikhil", "Revathi",
]
LAST_NAMES = [
    "Kumar", "Raj", "Subramanian", "Nair", "Reddy", "Sharma", "Iyer", "Menon",
    "Pillai", "Varma", "Das", "Gowda",
]

CASE_TITLE_BANK = [
    "Maintenance petition", "Property partition dispute", "Wage recovery claim",
    "Defective appliance refund", "Divorce settlement", "Tenancy eviction",
    "Consumer complaint for refund", "Service tax refund", "Child custody matter",
    "Land boundary dispute", "Salary arrears claim", "Insurance claim denial",
]

DOCUMENT_NAMES = [
    ("petition.pdf", "application/pdf"),
    ("evidence_photo.jpg", "image/jpeg"),
    ("agreement_scan.pdf", "application/pdf"),
    ("court_notice.pdf", "application/pdf"),
    ("voice_note.mp3", "audio/mpeg"),
    ("bank_statement.pdf", "application/pdf"),
]

BASE_DATE = date(2026, 11, 1)


def _slug(title: str, rng: random.Random, taken: set[str]) -> str:
    """NFKD-normalise, keep [A-Z0-9-], max 40 chars, collision-suffix with hash."""
    normalized = unicodedata.normalize("NFKD", title)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Z0-9]+", "-", ascii_only.upper()).strip("-")
    slug = re.sub(r"-+", "-", slug)[:40].rstrip("-")
    base = slug or "CASE"
    candidate = base
    salt = 0
    while candidate in taken:
        salt += 1
        digest = hashlib.sha256(f"{base}:{salt}".encode()).hexdigest()[:6]
        candidate = f"{base[:34]}-{digest.upper()}"
    taken.add(candidate)
    return candidate


def _full_name(rng: random.Random) -> str:
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def generate(
    *,
    users: int = 10,
    lawyers: int = 5,
    cases: int = 8,
    documents: int = 20,
    seed: int = 42,
) -> dict[str, list[dict]]:
    """Generate synthetic seed data. Deterministic for a given (seed, counts)."""
    rng = random.Random(seed)

    # --- Users ---------------------------------------------------------------
    user_rows: list[dict] = []
    used_emails: set[str] = set()
    for i in range(users):
        name = _full_name(rng)
        email = f"user{i + 1:03d}@example.com"
        while email in used_emails:
            email = f"user{i + 1:03d}.{rng.randint(10, 99)}@example.com"
        used_emails.add(email)
        state_code, _, cities = STATES[rng.randrange(len(STATES))]
        user_rows.append(
            {
                "id": f"u_{i + 1:04d}",
                "name": name,
                "email": email,
                "phone": f"+91-9{rng.randint(100000000, 999999999)}",
                "state_code": state_code,
                "city": rng.choice(cities),
                "created_at": (BASE_DATE + timedelta(days=rng.randrange(30))).isoformat(),
            }
        )

    # --- Lawyers (1:1 with a user) --------------------------------------------
    lawyer_rows: list[dict] = []
    for i in range(lawyers):
        state_code, state_name, cities = STATES[rng.randrange(len(STATES))]
        owner = user_rows[rng.randrange(len(user_rows))]
        lawyer_rows.append(
            {
                "id": f"l_{i + 1:04d}",
                "user_id": owner["id"],
                "name": f"Adv. {_full_name(rng)}",
                "bar_registration_no": (
                    f"{state_code}/{rng.randint(1000, 9999)}/{rng.randint(2015, 2025)}"
                ),
                "state_code": state_code,
                "state_name": state_name,
                "district": rng.choice(cities),
                "city": rng.choice(cities),
                "specialisations": rng.sample(CATEGORIES, k=rng.randint(1, 2)),
                "verified": rng.random() < 0.8,
                "premium": rng.random() < 0.3,
            }
        )

    # --- Cases (with §32-format case numbers) ----------------------------------
    case_rows: list[dict] = []
    seq_counters: dict[tuple[date, str, str], int] = {}
    taken_slugs: set[str] = set()
    for i in range(cases):
        owner = user_rows[rng.randrange(len(user_rows))]
        state_code = owner["state_code"]
        division = rng.choice(["civil", "criminal"])
        case_date = BASE_DATE + timedelta(days=rng.randrange(45))
        key = (case_date, state_code, DIVISION_CODES[division])
        seq_counters[key] = seq_counters.get(key, 0) + 1
        title = rng.choice(CASE_TITLE_BANK)
        slug = _slug(title, rng, taken_slugs)
        case_number = (
            f"91-{state_code}-{DIVISION_CODES[division]}"
            f"-{case_date.strftime('%y%m%d')}-{seq_counters[key]:04d}-{slug}"
        )
        court_state, court_name, court_level = COURTS[rng.randrange(len(COURTS))]
        case_rows.append(
            {
                "id": f"c_{i + 1:04d}",
                "user_id": owner["id"],
                "case_number": case_number,
                "title": title,
                "division": division,
                "category": rng.choice(CATEGORIES),
                "court_name": court_name,
                "court_level": court_level,
                "court_state_code": court_state,
                "status": rng.choice(["active", "active", "active", "closed"]),
                "created_at": case_date.isoformat(),
            }
        )

    # --- Documents (attached to cases) ------------------------------------------
    document_rows: list[dict] = []
    for i in range(documents):
        case = case_rows[rng.randrange(len(case_rows))]
        filename, mime = DOCUMENT_NAMES[rng.randrange(len(DOCUMENT_NAMES))]
        stem, ext = filename.rsplit(".", 1)
        document_rows.append(
            {
                "id": f"d_{i + 1:04d}",
                "case_id": case["id"],
                "filename": f"{stem}_{i + 1:03d}.{ext}",
                "mime_type": mime,
                "size_bytes": rng.randint(20_480, 200 * 1024),
                "drive_file_id": f"gdrive_{rng.getrandbits(48):012x}",
                "status": rng.choice(["processed", "processed", "pending"]),
            }
        )

    return {
        "users": user_rows,
        "lawyers": lawyer_rows,
        "cases": case_rows,
        "documents": document_rows,
    }
