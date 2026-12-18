from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from sensorcheck import __version__
from sensorcheck.cli import main


def test_check_text(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["check", str(fixtures / "desktop-healthy.csv")])
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("desktop-healthy.csv: No problems found (PASS)")
    assert "[PASS] GPU clocks held under load" in out


def test_check_fail_exit_code(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(fixtures / "laptop-throttling.csv")]) == 1
    assert main(["check", "--fail-on", "never", str(fixtures / "laptop-throttling.csv")]) == 0
    capsys.readouterr()


def test_fail_on_warn(fixtures: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log = tmp_path / "warn.csv"
    rows = ['Date,Time,"CPU Package [°C]"'] + [
        f"1.1.2026,10:{i // 60:02d}:{i % 60:02d}.000,92" for i in range(90)
    ]
    log.write_text("\n".join(rows) + "\n", encoding="utf-8")
    assert main(["check", str(log)]) == 0
    assert main(["check", "--fail-on", "warn", str(log)]) == 1
    capsys.readouterr()


def test_check_json(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(["check", "--json", str(fixtures / "gpu-hot-and-errors.csv")])
    data = json.loads(capsys.readouterr().out)
    assert data["tool"] == "sensorcheck"
    assert data["version"] == __version__
    assert data["verdict"] == "fail"
    assert data["samples"] == 600
    assert data["findings"][0]["status"] == "fail"
    assert {"check", "status", "title", "detail", "columns"} <= set(data["findings"][0])


@pytest.mark.parametrize(("fail_on", "exit_code"), [("fail", 1), ("never", 0)])
def test_batch_json_is_one_document_in_input_order(
    fixtures: Path, capsys: pytest.CaptureFixture[str], fail_on: str, exit_code: int
) -> None:
    paths = [str(fixtures / "desktop-healthy.csv"), str(fixtures / "laptop-throttling.csv")]
    assert main(["check", "--json", "--fail-on", fail_on, *paths]) == exit_code
    output = capsys.readouterr()
    assert output.err == ""
    reports = json.loads(output.out)
    assert isinstance(reports, list)
    assert [report["file"] for report in reports] == paths
    assert [report["verdict"] for report in reports] == ["pass", "fail"]
    for path, report in zip(paths, reports, strict=True):
        main(["check", "--json", path])
        assert json.loads(capsys.readouterr().out) == report


def test_batch_json_input_error_does_not_print_partial_report(
    fixtures: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = [str(fixtures / "desktop-healthy.csv"), str(tmp_path / "missing.csv")]
    assert main(["check", "--json", *paths]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "missing.csv" in output.err


def test_check_markdown(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(["check", "--markdown", str(fixtures / "laptop-throttling.csv")])
    out = capsys.readouterr().out
    assert out.startswith("**SensorCheck: Problems found** (FAIL)")
    assert "| FAIL | Thermal throttling in 60% of the log |" in out


def test_several_logs(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["check", str(fixtures / "desktop-healthy.csv"), str(fixtures / "laptop-throttling.csv")])
    out = capsys.readouterr().out
    assert code == 1
    assert out.count("samples over") == 2


def test_custom_limits(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(["check", "--gpu-memory", "112,115", str(fixtures / "gpu-hot-and-errors.csv")])
    assert "[PASS] GPU memory peaked" in capsys.readouterr().out


@pytest.mark.parametrize("value", ["90", "a,b", "100,90"])
def test_bad_limit_pairs(value: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["check", "--cpu-temp", value, "x.csv"])
    assert exc.value.code == 2
    capsys.readouterr()


def test_bad_load_value(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "--load", "0", str(fixtures / "desktop-healthy.csv")]) == 2
    assert "--load" in capsys.readouterr().err


def test_errors_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(tmp_path / "missing.csv")]) == 2
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b,c\n1,2,3\n")
    assert main(["check", str(bad)]) == 2
    assert "HWiNFO" in capsys.readouterr().err


def test_sensors_lists_columns_and_uses(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["sensors", str(fixtures / "laptop-throttling.csv")]) == 0
    out = capsys.readouterr().out
    assert "CPU Package [°C]  [CPU [#0]: Example 8-core laptop CPU: Enhanced]  -> cpu-temperature" in out
    assert "IA: Max Turbo Limit [Yes/No]  [CPU [#0]: Example 8-core laptop CPU]\n" in out


def test_module_entry_point(fixtures: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "sensorcheck", "--version"], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == f"sensorcheck {__version__}"


def test_generated_fixtures_are_up_to_date(fixtures: Path, tmp_path: Path) -> None:
    """The committed logs must match what generate.py writes."""
    script = (fixtures / "generate.py").read_text(encoding="utf-8")
    copy = tmp_path / "generate.py"
    copy.write_text(script, encoding="utf-8")
    subprocess.run([sys.executable, str(copy)], check=True, cwd=tmp_path)
    for name in ("laptop-throttling.csv", "desktop-healthy.csv", "gpu-hot-and-errors.csv"):
        assert (tmp_path / name).read_bytes() == (fixtures / name).read_bytes(), name
