"""Command line interface."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import replace

from . import __version__, checks, hwinfo
from .checks import STATUSES, Limits
from .report import json_report, markdown_report, text_report

EXIT_OK, EXIT_FAILED, EXIT_ERROR = 0, 1, 2


def _pair(text: str) -> tuple[float, float]:
    try:
        warn, fail = (float(x) for x in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("use WARN,FAIL in °C, for example 90,100") from None
    if warn > fail:
        raise argparse.ArgumentTypeError("the warning level must not be above the failure level")
    return warn, fail


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sensorcheck",
        description="Read a HWiNFO sensor log and say whether the PC throttled, overheated, "
        "dropped clocks under load or logged hardware errors.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="check one or more logs")
    check.add_argument("logs", nargs="+", help="HWiNFO CSV log files")
    fmt = check.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="print JSON")
    fmt.add_argument("--markdown", action="store_true", help="print Markdown, ready to paste in a forum")
    check.add_argument(
        "--fail-on",
        choices=["warn", "fail", "never"],
        default="fail",
        help="exit with code 1 when a log reaches this result (default: fail)",
    )
    defaults = Limits()
    check.add_argument("--cpu-temp", type=_pair, metavar="WARN,FAIL", default=defaults.cpu_temp)
    check.add_argument("--gpu-temp", type=_pair, metavar="WARN,FAIL", default=defaults.gpu_temp)
    check.add_argument("--gpu-hotspot", type=_pair, metavar="WARN,FAIL", default=defaults.gpu_hotspot)
    check.add_argument("--gpu-memory", type=_pair, metavar="WARN,FAIL", default=defaults.gpu_memory)
    check.add_argument("--drive-temp", type=_pair, metavar="WARN,FAIL", default=defaults.drive_temp)
    check.add_argument(
        "--load",
        type=float,
        default=defaults.load,
        metavar="PERCENT",
        help="usage at which a sample counts as under load (default: %(default)s)",
    )
    check.add_argument(
        "--drop",
        type=float,
        default=defaults.drop,
        metavar="PERCENT",
        help="how far below the typical loaded clock counts as a drop (default: %(default)s)",
    )

    sensors = sub.add_parser("sensors", help="list the sensors in a log and which checks use them")
    sensors.add_argument("log", help="a HWiNFO CSV log file")
    return parser


def _limits(args: argparse.Namespace) -> Limits:
    if not 0 < args.load <= 100 or not 0 < args.drop < 100:
        raise ValueError("--load must be in (0, 100] and --drop in (0, 100)")
    return replace(
        Limits(),
        cpu_temp=args.cpu_temp,
        gpu_temp=args.gpu_temp,
        gpu_hotspot=args.gpu_hotspot,
        gpu_memory=args.gpu_memory,
        drive_temp=args.drive_temp,
        load=args.load,
        drop=args.drop,
    )


def _check(args: argparse.Namespace) -> int:
    limits = _limits(args)
    reports = [checks.run(hwinfo.read(path), limits) for path in args.logs]
    for i, report in enumerate(reports):
        if args.json:
            sys.stdout.write(json_report(report))
        elif args.markdown:
            sys.stdout.write(("\n" if i else "") + markdown_report(report))
        else:
            sys.stdout.write(("\n" if i else "") + text_report(report))
    if args.fail_on == "never":
        return EXIT_OK
    threshold = STATUSES.index(args.fail_on)
    failed = any(STATUSES.index(r.verdict) >= threshold for r in reports)
    return EXIT_FAILED if failed else EXIT_OK


def _sensors(args: argparse.Namespace) -> int:
    log = hwinfo.read(args.log)
    used: dict[str, list[str]] = {}
    report = checks.run(log)
    for finding in report.findings:
        for header in finding.columns:
            used.setdefault(header, []).append(finding.check)
    for column in log.columns:
        tags = ", ".join(dict.fromkeys(used.get(column.header, [])))
        group = f"  [{column.group}]" if column.group else ""
        sys.stdout.write(f"{column.header}{group}" + (f"  -> {tags}" if tags else "") + "\n")
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "check":
            return _check(args)
        return _sensors(args)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"sensorcheck: error: {exc}\n")
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
