"""Read HWiNFO sensor logs (CSV).

HWiNFO writes one header row of sensor labels such as ``CPU Package [°C]``,
then one row per sample whose first two cells are the date and time. When
logging stops it may append the header again plus a row naming the sensor
group of each column. The file uses the Windows ANSI code page, so ``°`` is a
single 0xB0 byte; logs that went through other tools are often UTF-8, or carry
a replacement character or a question mark where the degree sign was.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

MAX_BYTES = 200 * 1024 * 1024

_UNIT = re.compile(r"^(?P<label>.*?)\s*\[(?P<unit>[^\[\]]*)\]\s*$")
_TIME = re.compile(r"^\s*(?:(?P<h>\d{1,2}):)?(?P<m>\d{1,2}):(?P<s>\d{1,2}(?:[.,]\d+)?)\s*$")
# Ways the "°C" unit arrives after a log has been through other tools. A lone
# "?" is what remains when both the degree sign and the C were lost.
_DEGREE_FIXES = ("\ufffdC", "\u00c2\u00b0C", "\u00baC", "\u00b0 C", "?C", "?", "\ufffd")


class LogError(ValueError):
    """The file is not a HWiNFO CSV log that can be read."""


@dataclass
class Column:
    index: int
    header: str
    label: str
    unit: str
    group: str = ""
    values: list[float | None] = field(default_factory=list)

    @property
    def is_flag(self) -> bool:
        return self.unit.lower() == "yes/no"

    def present(self) -> list[float]:
        return [v for v in self.values if v is not None]


@dataclass
class Log:
    path: str
    columns: list[Column]
    times: list[float]
    """Seconds since the first sample."""
    skipped_rows: int = 0

    @property
    def samples(self) -> int:
        return len(self.times)

    @property
    def duration(self) -> float:
        return self.times[-1] - self.times[0] if self.times else 0.0


def split_header(header: str) -> tuple[str, str]:
    """Split ``"CPU Package [°C]"`` into ``("CPU Package", "°C")``."""
    match = _UNIT.match(header)
    if not match:
        return header.strip(), ""
    unit = match["unit"].strip()
    for broken in _DEGREE_FIXES:
        if unit == broken:
            unit = "°C"
    if unit in ("°F", "�F", "Â°F"):
        unit = "°F"
    return match["label"].strip(), unit


def decode(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def parse_time(text: str) -> tuple[float, float] | None:
    """Return the clock time in seconds and the period after which it wraps.

    HWiNFO writes ``H:MM:SS.mmm``. Logs re-saved by a spreadsheet often lose
    the hours and keep ``MM:SS.f``, which wraps every hour instead of every day.
    """
    match = _TIME.match(text)
    if not match:
        return None
    seconds = int(match["m"]) * 60 + float(match["s"].replace(",", "."))
    if match["h"] is None:
        return seconds, 3600.0
    return int(match["h"]) * 3600 + seconds, 86400.0


def parse_value(text: str, decimal_comma: bool) -> float | None:
    text = text.strip()
    if not text:
        return None
    low = text.lower()
    if low == "yes":
        return 1.0
    if low == "no":
        return 0.0
    if decimal_comma:
        text = text.replace(".", "").replace(",", ".") if "," in text else text
    try:
        return float(text)
    except ValueError:
        return None


def _sniff_delimiter(first_line: str) -> str:
    return ";" if first_line.count(";") > first_line.count(",") else ","


def parse_text(text: str, path: str = "<log>") -> Log:
    first_line = text.split("\n", 1)[0]
    delimiter = _sniff_delimiter(first_line)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    rows = [r for r in rows if any(cell.strip() for cell in r)]
    if not rows:
        raise LogError("the file is empty")
    header = rows[0]
    if len(header) < 3 or header[0].strip().lower() != "date" or header[1].strip().lower() != "time":
        raise LogError("this does not look like a HWiNFO CSV log (the first columns should be Date and Time)")

    columns = []
    for i, name in enumerate(header[2:], start=2):
        label, unit = split_header(name)
        columns.append(Column(index=i, header=name, label=label, unit=unit))

    body = rows[1:]
    groups: list[str] | None = None
    for pos, row in enumerate(body):
        if [c.strip() for c in row] == [c.strip() for c in header]:
            tail = body[pos + 1 :]
            if tail and (len(tail[0]) < 2 or parse_time(tail[0][1]) is None):
                groups = tail[0]
            body = body[:pos]
            break

    decimal_comma = delimiter == ";"
    times: list[float] = []
    skipped = 0
    offset = 0.0
    previous: float | None = None
    for row in body:
        parsed = parse_time(row[1]) if len(row) > 1 else None
        if parsed is None:
            skipped += 1
            continue
        clock, period = parsed
        # The date column uses the Windows short date format, whose day and
        # month order cannot always be told apart, so midnight (or the hour,
        # for re-saved logs) is detected from the clock going backwards.
        if previous is not None and clock + 1.0 < previous:
            offset += period
        previous = clock
        times.append(clock + offset)
        for column in columns:
            cell = row[column.index] if column.index < len(row) else ""
            column.values.append(parse_value(cell, decimal_comma))

    if not times:
        raise LogError("the log has a header but no samples")
    start = times[0]
    times = [t - start for t in times]
    if groups is not None:
        for column in columns:
            if column.index < len(groups):
                column.group = groups[column.index].strip()
    return Log(path=path, columns=columns, times=times, skipped_rows=skipped)


def read(path: str | Path) -> Log:
    p = Path(path)
    size = p.stat().st_size
    if size > MAX_BYTES:
        raise LogError(f"{p} is larger than {MAX_BYTES // (1024 * 1024)} MB")
    return parse_text(decode(p.read_bytes()), str(p))
