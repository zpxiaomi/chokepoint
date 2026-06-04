from __future__ import annotations

import argparse
import asyncio
import os
import sys

from dotenv import load_dotenv


def main() -> None:
    load_dotenv()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY not set. Copy .env.example to .env and add your key.", file=sys.stderr)
        sys.exit(1)

    parser = argparse.ArgumentParser(
        description="Chokepoint Discovery Agent — AI/semiconductor supply chain research"
    )
    parser.add_argument("--seed", required=True, help="Demand-side trend to seed the search")
    parser.add_argument("--db", default="data/graph.db", help="Path to graph store (default: data/graph.db)")
    args = parser.parse_args()

    from .orchestrator import run_pipeline

    out_path = asyncio.run(run_pipeline(args.seed, args.db))

    if out_path is None:
        print("No briefs produced. Run with a valid seed and check that nodes were discovered.")
        return

    print(f"\nBriefs written to: {out_path}")


if __name__ == "__main__":
    main()
