from __future__ import annotations

from pathlib import Path

import pytest
from conftest import make_text

from sensorcheck import hwinfo
from sensorcheck.hwinfo import LogError, decode, parse_text, parse_time, parse_value, split_header


@pytest.mark.parametrize(
    ("header", "label", "unit"),
    [
        ("CPU Package [°C]", "CPU Package", "°C"),
        ("CPU Package [�C]", "CPU Package", "°C"),
        ("CPU Package [Â°C]", "CPU Package", "°C"),
        ("CPU Package [?]", "CPU Package", "°C"),
        ("CPU Package [?C]", "CPU Package", "°C"),
        ("Core Thermal Throttling (avg) [Yes/No]", "Core Thermal Throttling (avg)", "Yes/No"),
        ("Total Errors [#]", "Total Errors", "#"),
        ("No unit here", "No unit here", ""),
        ("Drive [C:] Free [%]", "Drive [C:] Free", "%"),
    ],
)
def test_split_header(header: str, label: str, unit: str) -> None:
    assert split_header(header) == (label, unit)


def test_parse_time_with_and_without_hours() -> None:
    assert parse_time("9:50:22.483") == pytest.approx((35422.483, 86400.0))
    assert parse_time("01:31.7") == pytest.approx((91.7, 3600.0))
    assert parse_time("12:00:00,5") == pytest.approx((43200.5, 86400.0))
    assert parse_time("Time") is None
    assert parse_time("") is None


def test_parse_value() -> None:
    assert parse_value("Yes", False) == 1.0
    assert parse_value("no", False) == 0.0
    assert parse_value("4,5", True) == 4.5
    assert parse_value("1.234,5", True) == 1234.5
    assert parse_value("3.25", False) == 3.25
    assert parse_value("", False) is None
    assert parse_value("n/a", False) is None


def test_decode_windows_1252_and_utf8() -> None:
    assert decode("CPU [°C]".encode("cp1252")) == "CPU [°C]"
    assert decode("﻿CPU [°C]".encode()) == "CPU [°C]"
    assert decode("CPU [°C]".encode("utf-16")) == "CPU [°C]"


def test_parse_reads_columns_and_times() -> None:
    log = parse_text(
        make_text({"CPU Package [°C]": [50, 51.5, ""], "Busy [Yes/No]": ["No", "Yes", "No"]}, 2.0)
    )
    assert log.samples == 3
    assert log.times == [0.0, 2.0, 4.0]
    temp, flag = log.columns
    assert (temp.label, temp.unit, temp.index) == ("CPU Package", "°C", 2)
    assert temp.values == [50.0, 51.5, None]
    assert flag.is_flag and flag.values == [0.0, 1.0, 0.0]


def test_footer_is_removed_and_groups_are_read() -> None:
    text = make_text({"CPU Package [°C]": [50, 51]})
    header = text.splitlines()[0]
    text += header + "\n" + ',,"CPU [#0]: Example"\n'
    log = parse_text(text)
    assert log.samples == 2
    assert log.columns[0].group == "CPU [#0]: Example"
    assert log.skipped_rows == 0


def test_footer_without_group_row() -> None:
    text = make_text({"A [W]": [1, 2]})
    text += text.splitlines()[0] + "\n"
    assert parse_text(text).samples == 2


def test_midnight_rollover() -> None:
    log = parse_text(make_text({"A [W]": [1, 2, 3, 4]}, interval=30.0, start=86400 - 60))
    assert log.times == [0.0, 30.0, 60.0, 90.0]


def test_hour_rollover_for_minute_only_times() -> None:
    text = 'Date,Time,"A [W]"\n1.1.2026,59:58.0,1\n1.1.2026,59:59.0,2\n1.1.2026,00:00.0,3\n'
    assert parse_text(text).times == [0.0, 1.0, 2.0]


def test_semicolon_logs_with_decimal_commas() -> None:
    text = 'Date;Time;"CPU Package [°C]"\n1.1.2026;10:00:00.000;55,5\n1.1.2026;10:00:01.000;56,0\n'
    log = parse_text(text)
    assert log.columns[0].values == [55.5, 56.0]


def test_rows_without_a_time_are_skipped() -> None:
    text = make_text({"A [W]": [1, 2]}) + "garbage,row,3\n"
    log = parse_text(text)
    assert log.samples == 2
    assert log.skipped_rows == 1


def test_short_rows_are_padded_with_missing_values() -> None:
    text = 'Date,Time,"A [W]","B [W]"\n1.1.2026,10:00:00.000,1\n'
    log = parse_text(text)
    assert log.columns[1].values == [None]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "empty"),
        ("a,b,c\n1,2,3\n", "HWiNFO"),
        ('Date,Time,"A [W]"\n', "no samples"),
    ],
)
def test_rejects_other_files(text: str, message: str) -> None:
    with pytest.raises(LogError, match=message):
        parse_text(text)


def test_read_refuses_huge_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "log.csv"
    path.write_text(make_text({"A [W]": [1]}))
    monkeypatch.setattr(hwinfo, "MAX_BYTES", 10)
    with pytest.raises(LogError, match="larger than"):
        hwinfo.read(path)


def test_read_fixture_in_windows_1252(fixtures: Path) -> None:
    raw = (fixtures / "laptop-throttling.csv").read_bytes()
    assert b"\xb0C" in raw  # the degree sign as HWiNFO writes it
    log = hwinfo.read(fixtures / "laptop-throttling.csv")
    assert log.samples == 300
    assert log.duration == pytest.approx(598.0)  # crosses midnight
    package = next(c for c in log.columns if c.label == "CPU Package")
    assert package.unit == "°C"
    assert package.group.endswith("Enhanced")
