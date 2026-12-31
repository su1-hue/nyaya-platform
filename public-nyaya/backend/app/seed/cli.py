"""CLI: python -m app.seed.cli --users N --cases N --seed N --out seed.json"""

from __future__ import annotations

import argparse
import json
import sys

from app.seed.generator import generate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic synthetic seed data (JSON)."
    )
    parser.add_argument("--users", type=int, default=10)
    parser.add_argument("--lawyers", type=int, default=5)
    parser.add_argument("--cases", type=int, default=8)
    parser.add_argument("--documents", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=str, default="-", help="Output file ('-' for stdout)")
    args = parser.parse_args(argv)

    data = generate(
        users=args.users,
        lawyers=args.lawyers,
        cases=args.cases,
        documents=args.documents,
        seed=args.seed,
    )
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    if args.out == "-":
        sys.stdout.write(payload + "\n")
    else:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(payload + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
