import csv
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from artifact_timeline.timeline import (TimelineError, normalize_timestamp, import_events,
                                        select, summarize, export_csv, load_sqlite, load_csv)


class TimeTests(unittest.TestCase):
    def test_offset_normalization_rollover_and_microseconds(self):
        self.assertEqual(normalize_timestamp("2026-01-01T01:02:03.123+03:00"),
                         "2025-12-31T22:02:03.123000Z")
        self.assertEqual(normalize_timestamp("2026-01-01T23:59:00-03:00"),
                         "2026-01-02T02:59:00.000000Z")

    def test_naive_explicit_policy(self):
        with self.assertRaises(TimelineError):
            normalize_timestamp("2026-01-01T00:00:00")
        self.assertEqual(normalize_timestamp("2026-01-01T00:00:00", "-03:00"),
                         "2026-01-01T03:00:00.000000Z")
        self.assertEqual(normalize_timestamp("2026-01-01T00:00:00Z", "-03:00"),
                         "2026-01-01T00:00:00.000000Z")

    def test_invalid_dates_and_offsets(self):
        for timestamp in ("2026-02-30T00:00:00Z", "2026-01-01T00:00:60Z",
                          "2026-01-01T00:00:00+15:00", "2026-01-01T00:00:00+03:70",
                          "2026-01-01T00:00:00-00:00", "2026-01-01",
                          "2026-01-01T00:00:00.01234567Z"):
            with self.subTest(timestamp=timestamp), self.assertRaises(TimelineError):
                normalize_timestamp(timestamp)


HEADER = ("artifact_id", "source", "timestamp", "event_type", "description")
ROWS = [
    ("1", "a", "2026-01-03T09:00:00-03:00", "login", "synthetic"),
    ("1", "a", "2026-01-03T12:00:00Z", "login", "synthetic"),
    ("1", "b", "2026-01-03T12:00:00Z", "login", "synthetic"),
    ("1", "a", "2026-01-03T12:00:00Z", "login", "different"),
    ("2", "a", "2026-01-03T12:30:00Z", "start", "synthetic"),
]


class ImportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "events.csv"
        self.write_csv(ROWS)

    def write_csv(self, rows):
        with self.path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(HEADER)
            writer.writerows(rows)

    def db(self, rows=ROWS):
        path = self.root / "events.db"
        conn = sqlite3.connect(path)
        try:
            with conn:
                conn.execute("CREATE TABLE events(artifact_id TEXT,source TEXT,timestamp TEXT,event_type TEXT,description TEXT)")
                conn.executemany("INSERT INTO events VALUES(?,?,?,?,?)", rows)
        finally:
            conn.close()
        return path

    def test_dedup_keeps_distinct_sources_and_content(self):
        events = import_events([self.path])
        self.assertEqual(len(events), 4)
        aggregate = [e for e in events if len(e.observations) > 1]
        self.assertEqual(len(aggregate), 1)
        self.assertEqual([row["row"] for row in aggregate[0].observations], [1, 2])
        self.assertEqual(summarize(events, events)["duplicate_observations"], 1)

    def test_cross_import_and_sqlite_read_only(self):
        db = self.db(ROWS[:1])
        before = hashlib.sha256(db.read_bytes()).hexdigest()
        events = import_events([self.path, db])
        after = hashlib.sha256(db.read_bytes()).hexdigest()
        self.assertEqual(before, after)
        self.assertFalse(Path(str(db) + "-wal").exists())
        self.assertFalse(Path(str(db) + "-journal").exists())
        self.assertEqual(len(events), 4)
        repeated = [e for e in events if len(e.observations) == 3][0]
        self.assertEqual(repeated.observations[-1]["input"], "2:events.db")

    def test_filter_half_open_and_exact(self):
        events = import_events([self.path])
        selected = select(events, "2026-01-03T12:00:00Z", "2026-01-03T12:30:00Z",
                          source="a", event_type="login")
        self.assertEqual(len(selected), 2)
        with self.assertRaises(TimelineError):
            select(events, "2026-01-03T12:30:00Z", "2026-01-03T12:30:00Z")

    def test_sqlite_sidecar_rejected(self):
        path = self.db()
        Path(str(path) + "-wal").touch()
        with self.assertRaises(TimelineError):
            list(load_sqlite(path))

    def test_sqlite_schema_failure(self):
        path = self.root / "invalid.db"
        conn = sqlite3.connect(path)
        with conn:
            conn.execute("CREATE TABLE events(foo TEXT)")
        conn.close()
        with self.assertRaises(TimelineError):
            list(load_sqlite(path))

    def test_csv_malformed_columns(self):
        self.write_csv([ROWS[0][:-1]])
        with self.assertRaises(TimelineError):
            list(load_csv(self.path))

    def test_csv_rejects_unclosed_quotes_without_merging_records(self):
        self.path.write_text(",".join(HEADER) + '\n1,a,2026-01-03T09:00:00Z,login,"unfinished\n'
                             '2,a,2026-01-03T12:00:00Z,logout,synthetic\n', encoding="utf-8")
        with self.assertRaises(TimelineError):
            list(load_csv(self.path))

    def test_csv_header_validation(self):
        self.path.write_text("wrong,columns\nx,y\n", encoding="utf-8")
        with self.assertRaises(TimelineError):
            import_events([self.path])

    def test_provenance_records_offset_assumption(self):
        self.write_csv([("1", "a", "2026-01-03T09:00:00", "login", "")])
        events = import_events([self.path], "-03:00")
        self.assertEqual(events[0].observations[0]["offset_assumption"], "-03:00")

    def test_csv_formula_guard(self):
        self.write_csv([("=1+1", "src", "2026-01-03T00:00:00Z", "login", " @SUM(A1)")])
        events = import_events([self.path])
        stream = io.StringIO()
        export_csv(events, stream)
        row = next(csv.DictReader(io.StringIO(stream.getvalue())))
        self.assertEqual(row["artifact_id"], "'=1+1")
        self.assertEqual(row["description"], "' @SUM(A1)")

    def test_cli_actual_subprocess_json_and_csv(self):
        run = subprocess.run([sys.executable, "-m", "artifact_timeline", str(self.path)],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["unique_events"], 4)
        run = subprocess.run([sys.executable, "-m", "artifact_timeline", str(self.path),
                              "--source", "b", "--format", "csv"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(run.stdout)))), 1)

    def test_cli_invalid_data_fails_without_report(self):
        self.write_csv([("1", "a", "bad", "login", "")])
        run = subprocess.run([sys.executable, "-m", "artifact_timeline", str(self.path)],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout, "")
        self.assertIn("timestamp", run.stderr)

    def test_sqlite_missing_path_not_created(self):
        path = self.root / "missing.db"
        with self.assertRaises(TimelineError):
            list(load_sqlite(path))
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
