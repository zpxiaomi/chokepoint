from __future__ import annotations

import argparse
import asyncio
import os
import sys

from dotenv import load_dotenv


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Chokepoint Discovery Agent — AI/semiconductor supply chain research"
    )
    parser.add_argument("--seed", help="Demand-side trend to seed the search")
    parser.add_argument("--db", default="data/graph.db", help="Path to graph store (default: data/graph.db)")
    parser.add_argument(
        "--resume", nargs="?", const="latest", metavar="RUN_ID",
        help="Resume an interrupted run. Omit RUN_ID to resume the latest incomplete run.",
    )
    parser.add_argument("--list-runs", action="store_true", help="List all runs in the graph store")
    args = parser.parse_args()

    if args.list_runs:
        _cmd_list_runs(args.db)
        return

    if args.resume:
        _cmd_resume(args.db, args.resume)
        return

    if not args.seed:
        parser.error("--seed is required when not using --resume or --list-runs")

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY not set. Copy .env.example to .env and add your key.", file=sys.stderr)
        sys.exit(1)

    from .orchestrator import run_pipeline
    out_path = asyncio.run(run_pipeline(args.seed, args.db))
    if out_path is None:
        print("No briefs produced. Run with a valid seed and check that nodes were discovered.")
    else:
        print(f"\nBriefs written to: {out_path}")


def _cmd_list_runs(db_path: str) -> None:
    from .store import GraphStore
    store = GraphStore(db_path)
    runs = store.list_runs()
    if not runs:
        print("No runs found in", db_path)
        return
    print(f"{'RUN ID':<22}  {'PHASES':>6}  SEED")
    print("-" * 70)
    for r in runs:
        phases = "".join(str(p) for p in sorted(r["phases_done"])) or "—"
        seed = r["seed"][:45] + ("…" if len(r["seed"]) > 45 else "")
        print(f"{r['run_id']:<22}  {phases:>6}  {seed}")


def _cmd_resume(db_path: str, run_id: str) -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY not set.", file=sys.stderr)
        sys.exit(1)

    from .store import GraphStore
    from .orchestrator import run_pipeline

    store = GraphStore(db_path)

    if run_id == "latest":
        run_id = store.get_latest_incomplete_run()
        if not run_id:
            print("No incomplete runs found in", db_path)
            sys.exit(0)
        print(f"Resuming latest incomplete run: {run_id}")

    seed = store._get_seed(run_id)
    if not seed:
        print(f"Run ID {run_id!r} not found in {db_path}", file=sys.stderr)
        sys.exit(1)

    out_path = asyncio.run(run_pipeline(seed, db_path, run_id=run_id))
    if out_path is None:
        print("Pipeline did not complete.")
    else:
        print(f"\nBriefs written to: {out_path}")


if __name__ == "__main__":
    main()
