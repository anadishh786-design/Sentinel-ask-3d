import argparse
import sys

from .importer import PublishError
from .validation import ValidationError
from .importer import publish_pack


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish a synthetic reference pack")
    parser.add_argument("--db", required=True, help="SQLite database path")
    parser.add_argument("--file", required=True, help="JSON reference pack path")
    args = parser.parse_args()

    try:
        print(publish_pack(args.db, args.file))
        return 0
    except (ValidationError, PublishError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"WRITE_FAILURE: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
