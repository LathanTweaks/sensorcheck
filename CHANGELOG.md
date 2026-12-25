# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Optional Tkinter desktop app with local analysis, findings and safe report exports.

### Fixed

- Report clock-drop duration without treating idle samples, missing readings,
  or logging pauses as continuous drops.
- Write one valid JSON array for a batch of logs; keep the existing JSON object
  for single-log commands.

## [0.1.0] - 2026-12-15

### Added

- `sensorcheck check` reads HWiNFO CSV logs and reports thermal throttling,
  critical temperature, power limits, CPU and GPU clock drops under load,
  CPU, GPU, GPU hot spot, GPU memory and drive temperatures, WHEA error
  counters, drive health flags, and problems with the log itself.
- Text, Markdown and JSON output, and exit codes for scripts (`--fail-on`).
- Options for every temperature level and for the load and clock drop rules.
- `sensorcheck sensors` lists a log's sensors and the checks that used them.
- The parser reads Windows-1252 and UTF-8 logs, comma and semicolon
  separators, HWiNFO's footer rows, and logs that cross midnight.

[Unreleased]: https://github.com/LathanTweaks/sensorcheck/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/LathanTweaks/sensorcheck/releases/tag/v0.1.0
