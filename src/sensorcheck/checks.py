"""Turn a HWiNFO log into findings: throttling, heat, clock drops and errors."""

from __future__ import annotations

import re
import statistics
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import pairwise

from .hwinfo import Column, Log

STATUSES = ("pass", "info", "warn", "fail")


def worse(a: str, b: str) -> str:
    return a if STATUSES.index(a) >= STATUSES.index(b) else b


@dataclass(frozen=True)
class Finding:
    check: str
    status: str
    title: str
    detail: str
    columns: tuple[str, ...] = ()


@dataclass(frozen=True)
class Limits:
    """Thresholds. The defaults are documented in docs/checks.md."""

    cpu_temp: tuple[float, float] = (90.0, 100.0)
    gpu_temp: tuple[float, float] = (85.0, 93.0)
    gpu_hotspot: tuple[float, float] = (100.0, 110.0)
    gpu_memory: tuple[float, float] = (100.0, 110.0)
    drive_temp: tuple[float, float] = (70.0, 80.0)
    load: float = 80.0
    """A sample counts as "under load" at or above this usage percentage."""
    drop: float = 15.0
    """A clock this many percent below the run's typical loaded clock is a drop."""
    min_loaded_samples: int = 10


@dataclass
class Report:
    log: Log
    findings: list[Finding] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        result = "pass"
        for finding in self.findings:
            result = worse(result, finding.status)
        return "pass" if result == "info" else result


def _matches(column: Column, *patterns: str) -> bool:
    return any(re.search(p, column.label, re.IGNORECASE) for p in patterns)


def _pct(part: int, whole: int) -> float:
    return 100.0 * part / whole if whole else 0.0


def _fmt_pct(value: float) -> str:
    return f"{value:.1f}%" if value < 10 else f"{value:.0f}%"


def _when(log: Log, index: int) -> str:
    seconds = int(log.times[index])
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


# --- Limit flags -------------------------------------------------------------

THERMAL_FLAGS = (
    r"thermal throttling",
    r"\bprochot\b",
    r"thermal event",
    r"running average thermal limit",
    r"performance limit - thermal",
    r"\bhtc\b",
    r"vr thermal alert",
)
CRITICAL_FLAGS = (r"critical temperature",)
POWER_FLAGS = (
    r"power limit exceeded",
    r"performance limit - power",
    r"rapl",
    r"\bpl[1-4]\b",
    r"\bppt\b",
    r"\b(vr )?tdc\b",
    r"\bedc\b",
)
# These flags are part of normal boosting and say nothing about a problem.
IGNORED_FLAGS = (
    r"max turbo limit",
    r"turbo attenuation",
    r"residency state regulation",
    r"reliability voltage",
    r"max operating voltage",
    r"performance limit - utilization",
    r"limit reasons \(avg\)",
    # Intel sets these "other" voltage and current flags most of the time,
    # even at idle, so they would only add noise.
    r"electrical design point",
    r"max vr voltage",
)


def _flag_columns(log: Log, patterns: Iterable[str]) -> list[Column]:
    return [
        c for c in log.columns if c.is_flag and _matches(c, *patterns) and not _matches(c, *IGNORED_FLAGS)
    ]


def _flag_summary(log: Log, columns: list[Column]) -> tuple[int, int, list[Column]]:
    """Samples where any of the columns is Yes, first such sample, columns that fired."""
    hits = 0
    first = -1
    fired = [c for c in columns if any(v == 1.0 for v in c.values)]
    for i in range(log.samples):
        if any(c.values[i] == 1.0 for c in fired):
            hits += 1
            if first < 0:
                first = i
    return hits, first, fired


def _names(columns: list[Column], limit: int = 3) -> str:
    labels = list(dict.fromkeys(c.label for c in columns))
    shown = ", ".join(labels[:limit])
    return shown + (f" and {len(labels) - limit} more" if len(labels) > limit else "")


def check_throttling(log: Log, limits: Limits) -> list[Finding]:
    findings = []
    critical = _flag_columns(log, CRITICAL_FLAGS)
    hits, first, fired = _flag_summary(log, critical)
    if fired:
        findings.append(
            Finding(
                "critical-temperature",
                "fail",
                "Critical temperature reached",
                f"{_names(fired)} reported a critical temperature in {hits} of {log.samples} samples, "
                f"first at {_when(log, first)}. The hardware shuts parts down near this point.",
                tuple(c.header for c in fired),
            )
        )

    thermal = _flag_columns(log, THERMAL_FLAGS)
    hits, first, fired = _flag_summary(log, thermal)
    if not thermal:
        findings.append(
            Finding(
                "thermal-throttling",
                "info",
                "No thermal throttling sensors in this log",
                "The log has no throttling flags, so throttling is judged from temperatures and clocks only.",
            )
        )
    elif not fired:
        findings.append(
            Finding(
                "thermal-throttling",
                "pass",
                "No thermal throttling",
                f"No throttling flag ({len(thermal)} in this log) was set in any of {log.samples} samples.",
            )
        )
    else:
        share = _pct(hits, log.samples)
        findings.append(
            Finding(
                "thermal-throttling",
                "fail" if share >= 5 else "warn",
                f"Thermal throttling in {_fmt_pct(share)} of the log",
                f"{_names(fired)} reported throttling in {hits} of {log.samples} samples, "
                f"first at {_when(log, first)}. The chip slowed itself down to stay cool.",
                tuple(c.header for c in fired),
            )
        )

    power = _flag_columns(log, POWER_FLAGS)
    hits, first, fired = _flag_summary(log, power)
    if fired:
        share = _pct(hits, log.samples)
        findings.append(
            Finding(
                "power-limit",
                "info",
                f"Power limit reached in {_fmt_pct(share)} of the log",
                f"{_names(fired)} reported a power or current limit in {hits} of {log.samples} samples, "
                f"first at {_when(log, first)}. This is normal under heavy load; it only matters if "
                "clocks also dropped.",
                tuple(c.header for c in fired),
            )
        )
    return findings


# --- Temperatures ------------------------------------------------------------


@dataclass(frozen=True)
class TempKind:
    check: str
    name: str
    patterns: tuple[str, ...]
    limit: Callable[[Limits], tuple[float, float]]
    exclude: tuple[str, ...] = ()


TEMP_KINDS = (
    TempKind(
        "cpu-temperature",
        "CPU",
        (r"^cpu package$", r"^cpu \(tctl/tdie\)$", r"^cpu die \(average\)$", r"^core max$", r"^cpu$"),
        lambda lim: lim.cpu_temp,
    ),
    TempKind(
        "gpu-temperature",
        "GPU",
        (r"^gpu temperature$",),
        lambda lim: lim.gpu_temp,
    ),
    TempKind(
        "gpu-hotspot",
        "GPU hot spot",
        (r"^gpu hot ?spot", r"^gpu junction"),
        lambda lim: lim.gpu_hotspot,
    ),
    TempKind(
        "gpu-memory-temperature",
        "GPU memory",
        (r"^gpu memory junction", r"^gpu memory temperature"),
        lambda lim: lim.gpu_memory,
    ),
    TempKind(
        "drive-temperature",
        "Drive",
        (r"^drive temperature", r"^drive airflow temperature"),
        lambda lim: lim.drive_temp,
    ),
)


def sustained_peak(values: list[float | None]) -> tuple[float, int] | None:
    """Highest level held for two samples in a row, and where it was reached.

    One-sample spikes are common in sensor logs and are not what makes a
    part throttle, so they are ignored. With a single sample, that sample is
    the peak.
    """
    present = [(i, v) for i, v in enumerate(values) if v is not None]
    if not present:
        return None
    if len(present) == 1:
        return present[0][1], present[0][0]
    best = None
    for (i, a), (j, b) in pairwise(present):
        level, where = (a, i) if a <= b else (b, j)
        if best is None or level > best[0]:
            best = (level, where)
    assert best is not None
    return best


def _to_celsius(column: Column, value: float) -> float:
    return (value - 32) * 5 / 9 if column.unit == "°F" else value


def check_temperatures(log: Log, limits: Limits) -> list[Finding]:
    findings = []
    for kind in TEMP_KINDS:
        columns = [c for c in log.columns if c.unit in ("°C", "°F") and _matches(c, *kind.patterns)]
        if not columns:
            continue
        warn_at, fail_at = kind.limit(limits)
        worst: tuple[float, int, Column] | None = None
        for column in columns:
            peak = sustained_peak(column.values)
            if peak is None:
                continue
            level = _to_celsius(column, peak[0])
            if worst is None or level > worst[0]:
                worst = (level, peak[1], column)
        if worst is None:
            continue
        level, index, column = worst
        status = "fail" if level >= fail_at else "warn" if level >= warn_at else "pass"
        where = f" ({column.group})" if column.group else ""
        detail = (
            f"{column.label}{where} held {level:.0f} °C at its hottest, at {_when(log, index)}. "
            f"SensorCheck warns at {warn_at:.0f} °C and fails at {fail_at:.0f} °C."
        )
        if kind.check == "cpu-temperature" and status != "pass":
            detail += " Some CPUs are designed to run at 95 °C under full load; check the throttling result."
        findings.append(
            Finding(kind.check, status, f"{kind.name} peaked at {level:.0f} °C", detail, (column.header,))
        )
    return findings


# --- Clock drops under load --------------------------------------------------


@dataclass(frozen=True)
class ClockPair:
    check: str
    name: str
    clock: tuple[str, ...]
    load: tuple[str, ...]


CLOCK_PAIRS = (
    ClockPair(
        "cpu-clock-drops",
        "CPU",
        (r"^core clocks \(avg\)$", r"^average effective clock$"),
        (r"^total cpu usage$", r"^total cpu utility$", r"^core utility \(avg\)$", r"^cpu utility$"),
    ),
    ClockPair(
        "gpu-clock-drops",
        "GPU",
        (r"^gpu clock$", r"^gpu core clock$"),
        (r"^gpu core load$", r"^gpu utilization$", r"^gpu load$", r"^gpu d3d usage$"),
    ),
)


def _first(log: Log, patterns: tuple[str, ...], unit: str) -> Column | None:
    for pattern in patterns:
        for column in log.columns:
            if column.unit == unit and re.search(pattern, column.label, re.IGNORECASE):
                return column
    return None


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    k = (len(ordered) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def check_clock_drops(log: Log, limits: Limits) -> list[Finding]:
    findings = []
    thermal = _flag_columns(log, THERMAL_FLAGS + CRITICAL_FLAGS)
    power = _flag_columns(log, POWER_FLAGS)
    for pair in CLOCK_PAIRS:
        clock = _first(log, pair.clock, "MHz")
        load = _first(log, pair.load, "%")
        if clock is None or load is None:
            continue
        loaded = [
            i
            for i in range(log.samples)
            if (lv := load.values[i]) is not None and lv >= limits.load and clock.values[i] is not None
        ]
        if len(loaded) < limits.min_loaded_samples:
            findings.append(
                Finding(
                    pair.check,
                    "info",
                    f"Not enough {pair.name} load to judge clocks",
                    f"Only {len(loaded)} samples had {load.label} at {limits.load:.0f}% or more; "
                    f"at least {limits.min_loaded_samples} are needed to judge {clock.label}.",
                    (clock.header, load.header),
                )
            )
            continue
        clocks = [v for i in loaded if (v := clock.values[i]) is not None]
        typical = _percentile(clocks, 0.9)
        floor = typical * (1 - limits.drop / 100)
        dropped = [i for i in loaded if (v := clock.values[i]) is not None and v < floor]
        share = _pct(len(dropped), len(loaded))
        columns = (clock.header, load.header)
        if not dropped:
            findings.append(
                Finding(
                    pair.check,
                    "pass",
                    f"{pair.name} clocks held under load",
                    f"Across {len(loaded)} loaded samples {clock.label} stayed within {limits.drop:.0f}% "
                    f"of its typical {typical:.0f} MHz.",
                    columns,
                )
            )
            continue
        longest = _longest_run(log, loaded, set(dropped))
        lowest = min(v for i in dropped if (v := clock.values[i]) is not None)
        causes = []
        if any(any(c.values[i] == 1.0 for c in thermal) for i in dropped):
            causes.append("thermal throttling")
        if any(any(c.values[i] == 1.0 for c in power) for i in dropped):
            causes.append("a power limit")
        cause = (
            f" The drops line up with {' and '.join(causes)}."
            if causes
            else " No throttling or power flag was set during the drops."
        )
        status = "fail" if share >= 20 else "warn" if share >= 5 else "info"
        findings.append(
            Finding(
                pair.check,
                status,
                f"{pair.name} clocks dropped in {_fmt_pct(share)} of loaded time",
                f"{clock.label} fell more than {limits.drop:.0f}% below its typical {typical:.0f} MHz "
                f"in {len(dropped)} of {len(loaded)} loaded samples, down to {lowest:.0f} MHz, "
                f"for up to {longest:.0f} s at a time.{cause}",
                columns,
            )
        )
    return findings


def _longest_run(log: Log, loaded: list[int], dropped: set[int]) -> float:
    interval = _interval(log)
    gap_limit = _gap_limit(interval)
    longest = 0.0
    start: int | None = None
    previous: int | None = None
    for i in loaded:
        if i not in dropped:
            start = previous = None
            continue
        # Skipped rows are not evidence that the clock stayed low.
        if (
            start is None
            or previous is None
            or i != previous + 1
            or not 0 <= log.times[i] - log.times[previous] <= gap_limit
        ):
            start = i
        longest = max(longest, log.times[i] - log.times[start] + interval)
        previous = i
    return longest


def _gap_limit(interval: float) -> float:
    return max(5.0, 5 * interval)


def _interval(log: Log) -> float:
    gaps = [b - a for a, b in pairwise(log.times) if b > a]
    return statistics.median(gaps) if gaps else 0.0


# --- Hardware errors ---------------------------------------------------------

ERROR_COUNTERS = (r"\bwhea\b", r"^total errors$", r"^corrected errors$", r"^uncorrected errors$")
DRIVE_FLAGS = ((r"^drive failure$", "fail"), (r"^drive warning$", "warn"))


def check_errors(log: Log, limits: Limits) -> list[Finding]:
    findings = []
    for column in log.columns:
        if column.is_flag or not _matches(column, *ERROR_COUNTERS):
            continue
        values = column.present()
        if len(values) < 2:
            continue
        rise = values[-1] - values[0]
        if rise > 0:
            group = f" ({column.group})" if column.group else ""
            findings.append(
                Finding(
                    "hardware-errors",
                    "warn",
                    f"{column.label} went up by {rise:.0f}",
                    f"{column.label}{group} rose from {values[0]:.0f} to {values[-1]:.0f} during the log. "
                    "Windows logs these as WHEA events; unstable overclocks and undervolts are a "
                    "common cause.",
                    (column.header,),
                )
            )
    for pattern, status in DRIVE_FLAGS:
        for column in log.columns:
            if column.is_flag and _matches(column, pattern) and any(v == 1.0 for v in column.values):
                group = f" ({column.group})" if column.group else ""
                findings.append(
                    Finding(
                        "drive-health",
                        status,
                        f"{column.label} reported",
                        f"{column.label}{group} was set during the log. Back up this drive.",
                        (column.header,),
                    )
                )
    return findings


# --- Log quality -------------------------------------------------------------


def check_log(log: Log, limits: Limits) -> list[Finding]:
    findings = []
    interval = _interval(log)
    if log.samples < 2:
        findings.append(
            Finding("log-length", "warn", "Only one sample", "Log for at least a minute under load.")
        )
        return findings
    if log.duration < 60:
        findings.append(
            Finding(
                "log-length",
                "warn",
                f"Short log ({log.duration:.0f} s)",
                "Problems from heat build up over minutes. Log for at least 10 minutes under load.",
            )
        )
    gap_limit = _gap_limit(interval)
    gaps = [(b - a, i) for i, (a, b) in enumerate(pairwise(log.times)) if b - a > gap_limit]
    if gaps:
        biggest, index = max(gaps)
        findings.append(
            Finding(
                "log-gaps",
                "info",
                f"{len(gaps)} gap{'s' if len(gaps) != 1 else ''} in the log",
                f"The longest is {biggest:.0f} s after {_when(log, index)}; the normal interval is "
                f"{interval:.1f} s. The system may have stalled, or logging was paused.",
            )
        )
    if log.skipped_rows:
        findings.append(
            Finding(
                "log-rows",
                "info",
                f"Skipped {log.skipped_rows} unreadable row{'s' if log.skipped_rows != 1 else ''}",
                "Rows without a valid time were ignored.",
            )
        )
    return findings


CHECKS = (check_throttling, check_clock_drops, check_temperatures, check_errors, check_log)


def run(log: Log, limits: Limits | None = None) -> Report:
    limits = limits or Limits()
    report = Report(log)
    for check in CHECKS:
        report.findings.extend(check(log, limits))
    return report
