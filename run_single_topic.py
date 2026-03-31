"""Entrypoint for validating one EduVideo topic end to end."""

from __future__ import annotations

import argparse
import json

from pipeline import build_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run EduVideo generation for a single topic.")
    parser.add_argument("--topic-id", type=str, default=None, help="Topic ID from topics.json.")
    parser.add_argument("--slug", type=str, default=None, help="Topic slug from topics.json.")
    parser.add_argument("--no-resume", action="store_true", help="Disable resume mode and regenerate work.")
    parser.add_argument("--force", action="store_true", help="Force regeneration even if files already exist.")
    args = parser.parse_args()

    if not args.topic_id and not args.slug:
        parser.error("Provide either --topic-id or --slug.")

    pipeline = build_pipeline()
    result = pipeline.run_single(
        topic_id=args.topic_id,
        slug=args.slug,
        resume=not args.no_resume,
        force=args.force,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
