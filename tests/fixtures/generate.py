"""Write the synthetic HWiNFO logs used by the tests and the README.

The logs follow HWiNFO's CSV layout: a header row of ``Label [unit]`` cells,
one row per sample starting with the date and time, Windows-1252 text, and a
footer made of the header again plus a row of sensor group names. All values
are made up by this script; none come from a real PC.

Run from the repository root:  python tests/fixtures/generate.py
"""

from __future__ import annotations

import csv
import io
import math
import random
from collections.abc import Callable
from pathlib import Path

HERE = Path(__file__).parent
Series = Callable[[int, float], object]


def write(name: str, interval: float, samples: int, columns: list[tuple[str, str, Series]]) -> None:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    header = ["Date", "Time"] + [label for _, label, _ in columns]
    groups = ["", ""] + [group for group, _, _ in columns]
    writer.writerow(header)
    start = 23 * 3600 + 55 * 60  # 23:55, so the logs cross midnight
    for i in range(samples):
        t = i * interval
        clock = (start + t) % 86400
        day = 14 if start + t < 86400 else 15
        stamp = f"{int(clock // 3600)}:{int(clock // 60 % 60):02d}:{clock % 60:06.3f}"
        row: list[object] = [f"{day}.12.2026", stamp]
        for _, _, series in columns:
            value = series(i, t)
            row.append(f"{value:.1f}" if isinstance(value, float) else value)
        writer.writerow(row)
    writer.writerow(header)
    writer.writerow(groups)
    (HERE / name).write_bytes(out.getvalue().encode("cp1252"))


def yes(condition: bool) -> str:
    return "Yes" if condition else "No"


def laptop() -> None:
    """A laptop that heats up under a long all-core load and throttles."""
    rng = random.Random(1)
    cpu = "CPU [#0]: Example 8-core laptop CPU"
    enh = "CPU [#0]: Example 8-core laptop CPU: Enhanced"
    load_from = 15  # samples

    def loaded(i: int) -> bool:
        return i >= load_from

    def temp(i: int, t: float) -> float:
        if not loaded(i):
            return 48.0 + rng.random() * 2
        return min(100.0, 62.0 + (i - load_from) * 0.35) + rng.random()

    temps = [temp(i, i * 2.0) for i in range(300)]

    def throttling(i: int) -> bool:
        return temps[i] >= 99.0

    write(
        "laptop-throttling.csv",
        2.0,
        300,
        [
            (
                cpu,
                "Core Clocks (avg) [MHz]",
                lambda i, t: (
                    1200.0 if not loaded(i) else (2900.0 if throttling(i) else 4300.0 - rng.random() * 50)
                ),
            ),
            (cpu, "Total CPU Usage [%]", lambda i, t: 4.0 if not loaded(i) else 100.0),
            (cpu, "Core Thermal Throttling (avg) [Yes/No]", lambda i, t: yes(throttling(i))),
            (cpu, "Core Critical Temperature (avg) [Yes/No]", lambda i, t: "No"),
            (cpu, "Core Power Limit Exceeded (avg) [Yes/No]", lambda i, t: yes(loaded(i) and i % 3 == 0)),
            (cpu, "IA: PROCHOT [Yes/No]", lambda i, t: yes(throttling(i))),
            (cpu, "IA: Max Turbo Limit [Yes/No]", lambda i, t: yes(loaded(i))),
            (enh, "CPU Package [°C]", lambda i, t: temps[i]),
            (enh, "CPU Package Power [W]", lambda i, t: 6.0 if not loaded(i) else 45.0),
            ("Windows Hardware Errors (WHEA)", "Total Errors [#]", lambda i, t: "0"),
        ],
    )


def desktop() -> None:
    """A gaming desktop that stays healthy during a game session."""
    rng = random.Random(2)
    cpu = "CPU [#0]: Example 12-core desktop CPU: Enhanced"
    gpu = "GPU [#0]: Example graphics card"
    write(
        "desktop-healthy.csv",
        1.0,
        900,
        [
            (cpu, "CPU (Tctl/Tdie) [°C]", lambda i, t: 68.0 + 6 * math.sin(t / 60) + rng.random()),
            (cpu, "Thermal Throttling (HTC) [Yes/No]", lambda i, t: "No"),
            (cpu, "Thermal Throttling (PROCHOT CPU) [Yes/No]", lambda i, t: "No"),
            (cpu, "Core Clocks (avg) [MHz]", lambda i, t: 4900.0 + rng.random() * 80),
            (cpu, "Total CPU Usage [%]", lambda i, t: 35.0 + rng.random() * 10),
            (gpu, "GPU Temperature [°C]", lambda i, t: 70.0 + 4 * math.sin(t / 90) + rng.random()),
            (gpu, "GPU Hot Spot Temperature [°C]", lambda i, t: 84.0 + 4 * math.sin(t / 90) + rng.random()),
            (gpu, "GPU Clock [MHz]", lambda i, t: 2700.0 + rng.random() * 60),
            (gpu, "GPU Core Load [%]", lambda i, t: 97.0 + rng.random() * 2),
            (gpu, "Performance Limit - Power [Yes/No]", lambda i, t: yes(i % 10 == 0)),
            (gpu, "Performance Limit - Thermal [Yes/No]", lambda i, t: "No"),
            (gpu, "Performance Limit - Reliability Voltage [Yes/No]", lambda i, t: "Yes"),
            ("S.M.A.R.T.: Example NVMe SSD", "Drive Temperature [°C]", lambda i, t: 45.0),
            ("Windows Hardware Errors (WHEA)", "Total Errors [#]", lambda i, t: "0"),
        ],
    )


def unstable_gpu() -> None:
    """A graphics card with a hot memory junction, clock sag and WHEA errors."""
    rng = random.Random(3)
    gpu = "GPU [#0]: Example graphics card"
    write(
        "gpu-hot-and-errors.csv",
        1.0,
        600,
        [
            (gpu, "GPU Temperature [°C]", lambda i, t: 80.0 + rng.random() * 2),
            (gpu, "GPU Hot Spot Temperature [°C]", lambda i, t: 96.0 + rng.random() * 2),
            (
                gpu,
                "GPU Memory Junction Temperature [°C]",
                lambda i, t: 104.0 + min(6.0, t / 60) + rng.random(),
            ),
            (gpu, "GPU Clock [MHz]", lambda i, t: 2100.0 if 200 <= i < 260 else 2550.0 + rng.random() * 30),
            (gpu, "GPU Core Load [%]", lambda i, t: 99.0),
            (gpu, "Performance Limit - Power [Yes/No]", lambda i, t: "No"),
            (gpu, "Performance Limit - Thermal [Yes/No]", lambda i, t: "No"),
            ("Windows Hardware Errors (WHEA)", "Total Errors [#]", lambda i, t: str(0 if i < 300 else 2)),
        ],
    )


if __name__ == "__main__":
    laptop()
    desktop()
    unstable_gpu()
