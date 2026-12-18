from __future__ import annotations

from pathlib import Path

import pytest
from conftest import make_log

from sensorcheck import checks, hwinfo
from sensorcheck.checks import Limits, sustained_peak


def by_check(report: checks.Report, name: str) -> list[checks.Finding]:
    return [f for f in report.findings if f.check == name]


def one(report: checks.Report, name: str) -> checks.Finding:
    found = by_check(report, name)
    assert len(found) == 1, found
    return found[0]


def test_sustained_peak_ignores_single_spikes() -> None:
    assert sustained_peak([50, 51, 99, 52, 53]) == (52, 3)
    assert sustained_peak([50, 95, 96, 60]) == (95, 1)
    assert sustained_peak([None, 70]) == (70, 1)
    assert sustained_peak([None, None]) is None


def test_worse_and_verdict() -> None:
    assert checks.worse("pass", "warn") == "warn"
    assert checks.worse("fail", "info") == "fail"
    log = make_log({"A [W]": [1] * 70})
    report = checks.Report(log, [checks.Finding("x", "info", "t", "d")])
    assert report.verdict == "pass"


def test_thermal_throttling_share_sets_status() -> None:
    few = ["Yes"] + ["No"] * 99
    many = ["Yes"] * 10 + ["No"] * 90
    for flags, status in ((few, "warn"), (many, "fail")):
        report = checks.run(make_log({"Core Thermal Throttling (avg) [Yes/No]": flags}))
        assert one(report, "thermal-throttling").status == status


def test_no_throttling_passes_and_missing_sensors_are_info() -> None:
    report = checks.run(make_log({"IA: PROCHOT [Yes/No]": ["No"] * 100}))
    assert one(report, "thermal-throttling").status == "pass"
    report = checks.run(make_log({"A [W]": [1] * 100}))
    assert one(report, "thermal-throttling").status == "info"


def test_normal_boost_flags_are_ignored() -> None:
    report = checks.run(
        make_log(
            {
                "IA: Max Turbo Limit [Yes/No]": ["Yes"] * 100,
                "Performance Limit - Reliability Voltage [Yes/No]": ["Yes"] * 100,
                "IA Limit Reasons (avg) [Yes/No]": ["Yes"] * 100,
            }
        )
    )
    assert one(report, "thermal-throttling").status == "info"
    assert not by_check(report, "power-limit")


def test_critical_temperature_fails() -> None:
    report = checks.run(make_log({"Core Critical Temperature (avg) [Yes/No]": ["No", "Yes"] + ["No"] * 98}))
    assert one(report, "critical-temperature").status == "fail"


def test_power_limit_is_information_only() -> None:
    report = checks.run(make_log({"IA: Package-Level RAPL/PBM PL1 [Yes/No]": ["Yes"] * 100}))
    finding = one(report, "power-limit")
    assert finding.status == "info"
    assert report.verdict == "pass"


@pytest.mark.parametrize(
    ("label", "peak", "status"),
    [
        ("CPU Package [°C]", 85, "pass"),
        ("CPU Package [°C]", 92, "warn"),
        ("CPU (Tctl/Tdie) [°C]", 100, "fail"),
        ("GPU Temperature [°C]", 88, "warn"),
        ("GPU Hot Spot Temperature [°C]", 111, "fail"),
        ("GPU Memory Junction Temperature [°C]", 104, "warn"),
        ("Drive Temperature [°C]", 72, "warn"),
    ],
)
def test_temperature_thresholds(label: str, peak: float, status: str) -> None:
    report = checks.run(make_log({label: [40] * 60 + [peak, peak] + [40] * 10}))
    finding = next(f for f in report.findings if f.columns == (label,))
    assert finding.status == status


def test_temperature_spike_of_one_sample_is_ignored() -> None:
    report = checks.run(make_log({"CPU Package [°C]": [60] * 60 + [105] + [60] * 10}))
    assert one(report, "cpu-temperature").status == "pass"


def test_fahrenheit_logs_are_converted() -> None:
    report = checks.run(make_log({"CPU Package [°F]": [203.0] * 70}))  # 95 °C
    finding = one(report, "cpu-temperature")
    assert finding.status == "warn"
    assert "95 °C" in finding.title


def test_custom_temperature_limits() -> None:
    log = make_log({"CPU Package [°C]": [95] * 70})
    assert one(checks.run(log), "cpu-temperature").status == "warn"
    assert one(checks.run(log, Limits(cpu_temp=(96, 99))), "cpu-temperature").status == "pass"


def test_hottest_of_several_sensors_is_reported() -> None:
    report = checks.run(make_log({"CPU Package [°C]": [70] * 70, "Core Max [°C]": [93] * 70}))
    finding = one(report, "cpu-temperature")
    assert finding.columns == ("Core Max [°C]",)


def _clock_log(clocks: list[float], load: list[float], **flags: list[str]) -> hwinfo.Log:
    columns: dict[str, list[object]] = {"GPU Clock [MHz]": list(clocks), "GPU Core Load [%]": list(load)}
    for name, values in flags.items():
        columns[name] = list(values)
    return make_log(columns)


def test_clock_drops_under_load() -> None:
    clocks = [2600.0] * 80 + [2000.0] * 20
    report = checks.run(_clock_log(clocks, [99] * 100))
    finding = one(report, "gpu-clock-drops")
    assert finding.status == "fail"
    assert "20%" in finding.title
    assert "2000 MHz" in finding.detail
    assert "up to 20 s" in finding.detail
    assert "No throttling or power flag" in finding.detail


@pytest.mark.parametrize("interruption", ["idle", "missing", "logging pause"])
def test_clock_drop_duration_does_not_bridge_interruption(interruption: str) -> None:
    clocks = [2600.0] * 40
    load = [99.0] * 40
    clocks[10] = clocks[11 if interruption == "logging pause" else 12] = 2000.0
    if interruption == "idle":
        load[11] = 5.0
    log = _clock_log(clocks, load)
    if interruption == "missing":
        log.columns[0].values[11] = None
    elif interruption == "logging pause":
        log.times[11:] = [t + 600 for t in log.times[11:]]
    finding = one(checks.run(log), "gpu-clock-drops")
    assert "for up to 1 s at a time" in finding.detail


def test_clock_drops_only_count_loaded_samples() -> None:
    clocks = [2600.0] * 80 + [300.0] * 20
    load = [99.0] * 80 + [5.0] * 20
    report = checks.run(_clock_log(clocks, load))
    assert one(report, "gpu-clock-drops").status == "pass"


def test_clock_drops_name_the_cause() -> None:
    clocks = [2600.0] * 90 + [2000.0] * 10
    thermal = ["No"] * 90 + ["Yes"] * 10
    power = ["No"] * 95 + ["Yes"] * 5
    log = _clock_log(
        clocks,
        [99] * 100,
        **{"Performance Limit - Thermal [Yes/No]": thermal, "Performance Limit - Power [Yes/No]": power},
    )
    finding = one(checks.run(log), "gpu-clock-drops")
    assert finding.status == "warn"
    assert "thermal throttling and a power limit" in finding.detail


def test_small_clock_dips_are_info() -> None:
    clocks = [2600.0] * 98 + [2000.0] * 2
    assert one(checks.run(_clock_log(clocks, [99] * 100)), "gpu-clock-drops").status == "info"


def test_not_enough_load_to_judge_clocks() -> None:
    report = checks.run(_clock_log([2600.0] * 100, [99.0] * 5 + [10.0] * 95))
    finding = one(report, "gpu-clock-drops")
    assert finding.status == "info"
    assert "Only 5 samples" in finding.detail


def test_cpu_clock_pair_uses_cpu_usage() -> None:
    log = make_log({"Core Clocks (avg) [MHz]": [4500] * 100, "Total CPU Usage [%]": [100] * 100})
    assert one(checks.run(log), "cpu-clock-drops").status == "pass"


def test_whea_errors_that_rise_warn() -> None:
    log = make_log({"Total Errors [#]": [0] * 50 + [3] * 50})
    finding = one(checks.run(log), "hardware-errors")
    assert finding.status == "warn"
    assert "from 0 to 3" in finding.detail


def test_whea_errors_that_stay_flat_pass_silently() -> None:
    assert not by_check(checks.run(make_log({"Total Errors [#]": [4] * 100})), "hardware-errors")


def test_drive_failure_flags() -> None:
    report = checks.run(make_log({"Drive Failure [Yes/No]": ["No", "Yes"] + ["No"] * 98}))
    assert one(report, "drive-health").status == "fail"
    report = checks.run(make_log({"Drive Warning [Yes/No]": ["Yes"] * 100}))
    assert one(report, "drive-health").status == "warn"


def test_short_logs_and_gaps() -> None:
    report = checks.run(make_log({"A [W]": [1] * 10}))
    assert one(report, "log-length").status == "warn"
    log = make_log({"A [W]": [1] * 100})
    log.times[50:] = [t + 120 for t in log.times[50:]]
    finding = one(checks.run(log), "log-gaps")
    assert "121 s" in finding.detail


def test_single_sample_log() -> None:
    report = checks.run(make_log({"CPU Package [°C]": [70]}))
    assert one(report, "log-length").title == "Only one sample"


def test_laptop_fixture(fixtures: Path) -> None:
    report = checks.run(hwinfo.read(fixtures / "laptop-throttling.csv"))
    assert report.verdict == "fail"
    assert one(report, "thermal-throttling").status == "fail"
    assert "thermal throttling" in one(report, "cpu-clock-drops").detail
    assert one(report, "power-limit").status == "info"


def test_desktop_fixture(fixtures: Path) -> None:
    report = checks.run(hwinfo.read(fixtures / "desktop-healthy.csv"))
    assert report.verdict == "pass"
    statuses = {f.check: f.status for f in report.findings}
    assert statuses["gpu-clock-drops"] == "pass"
    assert statuses["gpu-hotspot"] == "pass"


def test_gpu_fixture(fixtures: Path) -> None:
    report = checks.run(hwinfo.read(fixtures / "gpu-hot-and-errors.csv"))
    statuses = {f.check: f.status for f in report.findings}
    assert statuses["gpu-memory-temperature"] == "fail"
    assert statuses["hardware-errors"] == "warn"
    assert statuses["gpu-clock-drops"] == "warn"
