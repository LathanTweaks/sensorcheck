"""Render a report as text, Markdown or JSON."""

from __future__ import annotations

import json
from pathlib import Path

from . import __version__
from .checks import Finding, Report

ICONS = {"pass": "PASS", "info": "INFO", "warn": "WARN", "fail": "FAIL"}
VERDICTS = {
    "pass": "No problems found",
    "warn": "Worth a look",
    "fail": "Problems found",
}


def _summary(report: Report) -> str:
    log = report.log
    minutes, seconds = divmod(int(log.duration), 60)
    return f"{log.samples} samples over {minutes} min {seconds:02d} s, {len(log.columns)} sensors"


def _ordered(report: Report) -> list[Finding]:
    order = {"fail": 0, "warn": 1, "info": 2, "pass": 3}
    return sorted(report.findings, key=lambda f: order[f.status])


def text_report(report: Report) -> str:
    lines = [
        f"{Path(report.log.path).name}: {VERDICTS[report.verdict]} ({report.verdict.upper()})",
        _summary(report),
        "",
    ]
    for finding in _ordered(report):
        lines.append(f"[{ICONS[finding.status]}] {finding.title}")
        lines.append(f"       {finding.detail}")
    return "\n".join(lines) + "\n"


def markdown_report(report: Report) -> str:
    lines = [
        f"**SensorCheck: {VERDICTS[report.verdict]}** ({report.verdict.upper()})",
        "",
        f"`{Path(report.log.path).name}`: {_summary(report)}",
        "",
        "| Result | Check | Details |",
        "|---|---|---|",
    ]
    for finding in _ordered(report):
        detail = finding.detail.replace("|", "\\|")
        lines.append(f"| {ICONS[finding.status]} | {finding.title} | {detail} |")
    lines += ["", f"<sub>Made with SensorCheck {__version__} from a HWiNFO log.</sub>"]
    return "\n".join(lines) + "\n"


def _json_data(report: Report) -> dict[str, object]:
    log = report.log
    return {
        "tool": "sensorcheck",
        "version": __version__,
        "file": log.path,
        "verdict": report.verdict,
        "samples": log.samples,
        "duration_seconds": round(log.duration, 3),
        "sensors": len(log.columns),
        "findings": [
            {
                "check": f.check,
                "status": f.status,
                "title": f.title,
                "detail": f.detail,
                "columns": list(f.columns),
            }
            for f in _ordered(report)
        ],
    }


def json_report(report: Report) -> str:
    return json_reports([report])


def json_reports(reports: list[Report]) -> str:
    items = [_json_data(report) for report in reports]
    return json.dumps(items[0] if len(items) == 1 else items, indent=2, ensure_ascii=False) + "\n"
