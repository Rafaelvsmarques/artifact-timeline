"""Validated read-only imports, timestamp normalization, provenance and filtering."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sqlite3
from collections import Counter
import hashlib
import json
from dataclasses import dataclass, field
from typing import Iterable

FIELDS = ("artifact_id", "source", "timestamp", "event_type", "description")
MAX_ROWS = 50_000
MAX_INPUTS = 20
MAX_CSV_BYTES = 25 * 1024 * 1024
MAX_SQLITE_BYTES = 100 * 1024 * 1024
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(Z|[+-]\d{2}:\d{2})?$")
OFFSET = re.compile(r"^([+-])(\d{2}):(\d{2})$")


class TimelineError(ValueError):
    """Invalid timeline input."""


def fixed_offset(value: str) -> timezone:
    """Accept UTC or an explicit fixed UTC offset, up to 14 hours."""
    if value == "Z":
        return timezone.utc
    match = OFFSET.fullmatch(value)
    if not match:
        raise TimelineError("offset must be Z or ±HH:MM")
    sign, h, m = match.groups()
    hours, minutes = int(h), int(m)
    if hours > 14 or minutes > 59 or (hours == 14 and minutes):
        raise TimelineError("offset outside ±14:00")
    if value == "-00:00":
        raise TimelineError("-00:00 indicates unknown local offset; use a known offset")
    delta = timedelta(hours=hours, minutes=minutes)
    return timezone(-delta if sign == "-" else delta)


def normalize_timestamp(value: str, assume_offset: str | None = None) -> str:
    """Normalize strict ISO-8601 timestamps to fixed-width microsecond UTC."""
    if not isinstance(value, str):
        raise TimelineError("timestamp must be text")
    match = STAMP.fullmatch(value)
    if not match:
        raise TimelineError("timestamp must be YYYY-MM-DDTHH:MM:SS[.ffffff][Z|±HH:MM]")
    suffix = match.group(1)
    if suffix is None and assume_offset is None:
        raise TimelineError("timestamp has no UTC offset; explicitly provide --assume-offset")
    # Valide os deslocamentos UTC separadamente: datetime aceita combinações mais amplas de horas e minutos.
    tz = fixed_offset(suffix or assume_offset)
    base = value[:-len(suffix)] if suffix else value
    try:
        stamp = datetime.fromisoformat(base).replace(tzinfo=tz)
        return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError) as exc:
        raise TimelineError("invalid calendar date or time") from exc


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def text_field(data, field_name: str, limit: int, allow_empty: bool = False) -> str:
    if not isinstance(data, str) or len(data) > limit or (not allow_empty and not data.strip()):
        raise TimelineError(f"{field_name} must be text with at most {limit} characters" +
                            ("" if allow_empty else " and cannot be blank"))
    if any((ord(char) < 32 and char not in "\n\t") or char == "\x7f" for char in data):
        raise TimelineError(f"{field_name} contains prohibited control characters")
    return data


@dataclass
class Event:
    artifact_id: str
    source: str
    timestamp_utc: str
    event_type: str
    description: str
    observations: list[dict] = field(default_factory=list)

    def identity(self) -> tuple[str, ...]:
        # Deduplicação exige identidade semântica exata; descrição, origem, ID ou tipo distintos não são mesclados.
        return (self.artifact_id, self.source, self.timestamp_utc,
                self.event_type, self.description)

    def as_dict(self) -> dict:
        return {
            "event_id": hashlib.sha256(canonical(self.identity()).encode("utf-8")).hexdigest(),
            "artifact_id": self.artifact_id, "source": self.source,
            "timestamp_utc": self.timestamp_utc, "event_type": self.event_type,
            "description": self.description, "observations": self.observations
        }


def _event(row: dict, label: str, row_id: int, assume_offset: str | None) -> Event:
    try:
        raw_stamp = row["timestamp"]
        normalized = normalize_timestamp(raw_stamp, assume_offset)
        explicit = STAMP.fullmatch(raw_stamp).group(1)
        return Event(
            text_field(row["artifact_id"], "artifact_id", 200),
            text_field(row["source"], "source", 200),
            normalized,
            text_field(row["event_type"], "event_type", 120),
            text_field(row["description"], "description", 3000, allow_empty=True),
            [{"input": label, "row": row_id, "original_timestamp": raw_stamp,
              "offset_assumption": None if explicit else assume_offset}]
        )
    except (KeyError, TimelineError) as exc:
        raise TimelineError(f"{label} row {row_id}: {exc}") from exc


def _check_file(path: Path, size: int) -> None:
    if not path.is_file() or path.stat().st_size > size:
        raise TimelineError(f"{path.name}: missing regular file or input exceeds size limit")


def load_csv(path: str | Path, label: str | None = None,
             assume_offset: str | None = None) -> Iterable[Event]:
    path = Path(path)
    label = label or path.name
    _check_file(path, MAX_CSV_BYTES)
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        # Aspas abertas sem fechamento não podem absorver registros posteriores.
        reader = csv.DictReader(stream, strict=True)
        try:
            if reader.fieldnames is None or len(reader.fieldnames) != len(FIELDS) or set(reader.fieldnames) != set(FIELDS):
                raise TimelineError(f"{label}: CSV header must contain exactly {', '.join(FIELDS)}")
            for index, row in enumerate(reader, 1):
                if index > MAX_ROWS:
                    raise TimelineError(f"{label}: exceeds {MAX_ROWS} data records")
                if None in row or any(value is None for value in row.values()):
                    raise TimelineError(f"{label} record {index}: inconsistent CSV column count")
                yield _event(row, label, index, assume_offset)
        except csv.Error as exc:
            raise TimelineError(f"{label} line {reader.line_num}: malformed CSV") from exc


def load_sqlite(path: str | Path, label: str | None = None,
                assume_offset: str | None = None) -> Iterable[Event]:
    path = Path(path).resolve()
    label = label or path.name
    _check_file(path, MAX_SQLITE_BYTES)
    # Não importe bancos em uso ou sem checkpoint. immutable=1 só é válido
    # para uma cópia estática e fechada, evitando escritas de journal e bloqueio.
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise TimelineError(f"{label}: journal/WAL sidecar present; use a static closed snapshot")
    uri = path.as_uri() + "?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("PRAGMA trusted_schema=OFF")
        schema = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='events'").fetchone()
        if not schema or not schema["sql"].upper().lstrip().startswith("CREATE TABLE"):
            raise TimelineError(f"{label}: expected an ordinary events table")
        # SQL fixo: não aceite consultas arbitrárias nem tabelas definidas pelo usuário.
        query = "SELECT artifact_id, source, timestamp, event_type, description FROM events ORDER BY rowid"
        for index, row in enumerate(conn.execute(query), 1):
            if index > MAX_ROWS:
                raise TimelineError(f"{label}: exceeds {MAX_ROWS} data records")
            yield _event(dict(row), label, index, assume_offset)
    except sqlite3.Error as exc:
        raise TimelineError(f"{label}: unreadable SQLite snapshot or unsupported events schema") from exc
    finally:
        conn.close()


def import_events(paths: list[str | Path], assume_offset: str | None = None) -> list[Event]:
    if not 1 <= len(paths) <= MAX_INPUTS:
        raise TimelineError(f"provide 1–{MAX_INPUTS} input files")
    if assume_offset is not None:
        fixed_offset(assume_offset)
    unique: dict[tuple, Event] = {}
    total = 0
    for index, raw_path in enumerate(paths, 1):
        path = Path(raw_path)
        label = f"{index}:{path.name}"
        extension = path.suffix.lower()
        if extension == ".csv":
            stream = load_csv(path, label, assume_offset)
        elif extension in (".db", ".sqlite", ".sqlite3"):
            stream = load_sqlite(path, label, assume_offset)
        else:
            raise TimelineError(f"{label}: only .csv, .db, .sqlite or .sqlite3 supported")
        for event in stream:
            total += 1
            if total > MAX_ROWS:
                raise TimelineError(f"combined imports exceed {MAX_ROWS} observations")
            key = event.identity()
            if key in unique:
                unique[key].observations.extend(event.observations)
            else:
                unique[key] = event
    return sorted(unique.values(), key=lambda event: (event.timestamp_utc, event.identity()))


def select(events: list[Event], start: str | None = None, end: str | None = None,
           source: str | None = None, event_type: str | None = None) -> list[Event]:
    lower = normalize_timestamp(start) if start else None
    upper = normalize_timestamp(end) if end else None
    if lower and upper and lower >= upper:
        raise TimelineError("start must precede end")
    return [e for e in events if
            (lower is None or e.timestamp_utc >= lower) and
            (upper is None or e.timestamp_utc < upper) and
            (source is None or e.source == source) and
            (event_type is None or e.event_type == event_type)]


def summarize(all_events: list[Event], selected: list[Event]) -> dict:
    observations = sum(len(event.observations) for event in all_events)
    return {"schema_version": 1, "input_observations": observations,
            "unique_events": len(all_events), "duplicate_observations": observations - len(all_events),
            "selected_events": len(selected),
            "selected_sources": dict(sorted(Counter(e.source for e in selected).items())),
            "events": [event.as_dict() for event in selected],
            "warning": "Synthetic demo; normalized times do not authenticate origin or establish causation."}


def safe_csv_cell(value: str) -> str:
    """Neutralize spreadsheet formula prefixes in exported text cells."""
    # Espaços podem preceder uma fórmula de planilha; valide de modo conservador.
    return "'" + value if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")) else value


def export_csv(events: list[Event], destination) -> None:
    columns = ("event_id", "timestamp_utc", "artifact_id", "source", "event_type",
               "description", "observation_count", "observations")
    writer = csv.DictWriter(destination, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for event in events:
        item = event.as_dict()
        observations = item.pop("observations")
        item["observations"] = canonical(observations)
        item["observation_count"] = str(len(observations))
        writer.writerow({key: safe_csv_cell(str(item[key])) for key in columns})
