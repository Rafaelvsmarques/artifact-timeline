from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys

from .timeline import import_events, select, summarize, export_csv, TimelineError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build a timeline from synthetic artifact snapshots.")
    parser.add_argument("inputs", nargs="+", help="CSV or closed static SQLite snapshots")
    parser.add_argument("--assume-offset", help="Explicit fixed offset for offset-free rows (e.g. -03:00)")
    parser.add_argument("--start", help="Inclusive start ISO-8601 timestamp with offset")
    parser.add_argument("--end", help="Exclusive end ISO-8601 timestamp with offset")
    parser.add_argument("--source", help="Exact source field filter")
    parser.add_argument("--event-type", help="Exact event type filter")
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    args = parser.parse_args(argv)
    try:
        events = import_events(args.inputs, args.assume_offset)
        selected = select(events, args.start, args.end, args.source, args.event_type)
        if args.format == "csv":
            export_csv(selected, sys.stdout)
        else:
            print(json.dumps(summarize(events, selected), ensure_ascii=False, indent=2))
        return 0
    except (TimelineError, OSError, UnicodeError, csv.Error, sqlite3.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
