"""Headless tests of the desktop workflow and export safety."""

import json
from pathlib import Path

import pytest

from sensorcheck.gui import analyze_log, render, save_report

FIXTURES = Path(__file__).parent / "fixtures"


def test_analyze_and_export(tmp_path):
    report = analyze_log(str(FIXTURES / "laptop-throttling.csv"))
    assert report.verdict == "fail"
    assert "Problems found" in render(report, "Text")
    assert "SensorCheck" in render(report, "Markdown")
    assert json.loads(render(report, "JSON"))["verdict"] == "fail"
    output = tmp_path / "report.json"
    save_report(report, str(output), "JSON")
    assert json.loads(output.read_text(encoding="utf-8"))["verdict"] == "fail"
    with pytest.raises(FileExistsError):
        save_report(report, str(output), "JSON")
    with pytest.raises(ValueError):
        save_report(report, report.log.path, "Text")


def test_healthy_and_bad_log(tmp_path):
    assert analyze_log(str(FIXTURES / "desktop-healthy.csv")).verdict == "pass"
    with pytest.raises(OSError):
        analyze_log(str(tmp_path / "missing.csv"))


def test_desktop_widgets_if_display_available(monkeypatch):
    import time
    from threading import Event

    tk = pytest.importorskip("tkinter")
    from sensorcheck.gui import Desktop

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk display not available")
    root.withdraw()
    try:
        app = Desktop(root, str(FIXTURES / "laptop-throttling.csv"))
        app.start()
        deadline = time.monotonic() + 10
        while app.report is None and time.monotonic() < deadline:
            root.update()
            time.sleep(0.02)
        assert app.report is not None
        assert "FAIL" in app.summary.get()
        assert "Problems found" in app.output.get("1.0", "end")
        assert str(app.save.cget("state")) == "normal"
        # Editing a path removes the old result and disables both export actions.
        app.path.set(str(FIXTURES / "desktop-healthy.csv"))
        assert app.report is None
        assert app.output.get("1.0", "end").strip() == ""
        assert str(app.save.cget("state")) == "disabled"
        assert str(app.copy.cget("state")) == "disabled"

        # Simulate a queued result from an old request completing after a path edit.
        gate = Event()

        def slow_analysis(path):
            gate.wait(timeout=5)
            return analyze_log(path)

        monkeypatch.setattr("sensorcheck.gui.analyze_log", slow_analysis)
        app.start()
        app.path.set(str(FIXTURES / "laptop-throttling.csv"))
        gate.set()
        deadline = time.monotonic() + 10
        while app.busy and time.monotonic() < deadline:
            root.update()
            time.sleep(0.02)
        assert not app.busy
        assert app.report is None
        assert str(app.save.cget("state")) == "disabled"
        # A subsequent fresh request still completes and enables export.
        app.start()
        deadline = time.monotonic() + 10
        while app.busy and time.monotonic() < deadline:
            root.update()
            time.sleep(0.02)
        assert app.report is not None
        assert app.report.verdict == "fail"
        assert str(app.save.cget("state")) == "normal"
    finally:
        root.destroy()
