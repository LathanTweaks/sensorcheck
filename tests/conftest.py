from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from sensorcheck import hwinfo
from sensorcheck.hwinfo import Log

FIXTURES = Path(__file__).parent / "fixtures"


def make_text(columns: dict[str, Sequence[object]], interval: float = 1.0, start: float = 0.0) -> str:
    """Build a minimal HWiNFO-style CSV with one row per value."""
    names = list(columns)
    samples = len(next(iter(columns.values()))) if columns else 0
    lines = [",".join(["Date", "Time", *(f'"{n}"' for n in names)])]
    for i in range(samples):
        t = (start + i * interval) % 86400
        stamp = f"{int(t // 3600)}:{int(t // 60 % 60):02d}:{t % 60:06.3f}"
        cells = [str(columns[n][i]) for n in names]
        lines.append(",".join(["1.1.2026", stamp, *cells]))
    return "\n".join(lines) + "\n"


def make_log(columns: dict[str, Sequence[object]], interval: float = 1.0) -> Log:
    return hwinfo.parse_text(make_text(columns, interval))


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES
