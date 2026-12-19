"""Create a synthetic, closed SQLite snapshot for the demo (exclusive creation)."""
import argparse
import os
from pathlib import Path
import sqlite3
from contextlib import closing

parser = argparse.ArgumentParser()
parser.add_argument("output")
path = Path(parser.parse_args().output)
fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
os.close(fd)
try:
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE events(artifact_id TEXT,source TEXT,timestamp TEXT,event_type TEXT,description TEXT)")
        conn.executemany("INSERT INTO events VALUES(?,?,?,?,?)", [
            ("LAB-002", "workstation", "2026-01-03T12:31:00+00:00", "login", "Synthetic login event"),
            ("LAB-004", "application", "2026-01-03T10:00:00-03:00", "service", "Synthetic service event")
        ])
except Exception:
    path.unlink(missing_ok=True)
    raise
print(f"Created synthetic snapshot: {path.name}")
