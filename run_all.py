"""Entrypoint for large overnight EduVideo runs."""

from __future__ import annotations

import argparse
import json

from pipeline import build_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run EduVideo generation for many topics.")
    parser.add_argument("--limit", type=int, default=None, help="Optional cap on number of topics to process.")
    parser.add_argument("--start-index", type=int, default=0, help="Zero-based offset into topics.json.")
    parser.add_argument("--no-resume", action="store_true", help="Disable resume mode and regenerate work.")
    parser.add_argument("--force", action="store_true", help="Force regeneration even if files already exist.")
    args = parser.parse_args()

    pipeline = build_pipeline()
    result = pipeline.run_all(
        limit=args.limit,
        start_index=args.start_index,
        resume=not args.no_resume,
        force=args.force,
    )
    print(json.dumps(result["stats"], indent=2))


if __name__ == "__main__":
    main()
