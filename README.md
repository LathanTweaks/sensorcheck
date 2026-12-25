# SensorCheck

[![CI](https://github.com/LathanTweaks/sensorcheck/actions/workflows/ci.yml/badge.svg)](https://github.com/LathanTweaks/sensorcheck/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Read a HWiNFO sensor log and get a plain answer: did the PC throttle, overheat,
drop clocks under load, or log hardware errors?**

HWiNFO can log hundreds of sensors to a CSV file, which is the best evidence you
can collect when a game stutters or a laptop feels slow. But a ten-minute log is
a spreadsheet with 600 columns, and "post your HWiNFO log" usually ends with
someone scrolling through it by eye. SensorCheck reads the log and tells you
what happened, when, and which sensors show it.

```text
$ sensorcheck check laptop-throttling.csv
laptop-throttling.csv: Problems found (FAIL)
300 samples over 9 min 58 s, 10 sensors

[FAIL] Thermal throttling in 60% of the log
       Core Thermal Throttling (avg), IA: PROCHOT reported throttling in 181 of 300 samples, first at 0:03:58. The chip slowed itself down to stay cool.
[FAIL] CPU clocks dropped in 64% of loaded time
       Core Clocks (avg) fell more than 15% below its typical 4286 MHz in 181 of 285 loaded samples, down to 2900 MHz, for up to 362 s at a time. The drops line up with thermal throttling and a power limit.
[FAIL] CPU peaked at 101 °C
       CPU Package (CPU [#0]: Example 8-core laptop CPU: Enhanced) held 101 °C at its hottest, at 0:09:38. SensorCheck warns at 90 °C and fails at 100 °C. Some CPUs are designed to run at 95 °C under full load; check the throttling result.
[INFO] Power limit reached in 32% of the log
       Core Power Limit Exceeded (avg) reported a power or current limit in 95 of 300 samples, first at 0:00:30. This is normal under heavy load; it only matters if clocks also dropped.
```

That output comes from [`tests/fixtures/laptop-throttling.csv`](tests/fixtures/laptop-throttling.csv),
a synthetic log written by [`generate.py`](tests/fixtures/generate.py).

## What it checks

- **Throttling.** The hardware's own throttling flags (thermal throttling,
  PROCHOT, critical temperature, GPU thermal limit), with how often and when.
- **Clock drops under load.** CPU and GPU clocks that fall well below their
  typical speed while the part is busy, and whether a throttling or power flag
  was set at the same moment.
- **Temperatures.** CPU, GPU, GPU hot spot, GPU memory and drive temperatures
  against levels you can change. Single-sample spikes are ignored.
- **Hardware errors.** WHEA error counters that went up, and drive failure or
  warning flags.
- **The log.** Too short to judge, gaps where the system stalled, unreadable rows.

Power limits are reported but never fail a log, because CPUs and GPUs reach them
by design. Every rule and threshold is listed in [docs/checks.md](docs/checks.md).

## Install

SensorCheck needs Python 3.10 or newer and has no dependencies.

```bash
pipx install git+https://github.com/LathanTweaks/sensorcheck
```

`pip install git+https://github.com/LathanTweaks/sensorcheck` works too.

## Record a log

1. In HWiNFO, open **Sensors**.
2. Click the **Logging start** button (the page with a green plus) and choose
   where to save the CSV file.
3. Do the thing that goes wrong: play the game, run the render, run a stress
   test. Ten minutes or more is best, because heat builds up slowly.
4. Click the button again to stop logging.

## Desktop app (no command line needed after setup)

With Python + Tk installed, double-click **SensorCheck.pyw** in a downloaded
checkout on Windows. After installing the package, the desktop entry point is
**sensorcheck-gui** (or launch with `python -m sensorcheck.gui`). On Linux, install
your distribution's Tkinter package if it is not already available.

Choose your HWiNFO CSV with **Browse**, review the color-coded findings, and copy or
save a Text, Markdown, or JSON report. The interface remains responsive during
analysis and keeps the log unchanged. It will not replace an existing report file.
The desktop uses the same default checks as the CLI. Custom thresholds and batch
analysis remain available in the CLI.

## Use

```bash
sensorcheck check log.csv                    # plain text
sensorcheck check --markdown log.csv         # a table to paste into a forum or Discord
sensorcheck check --json log.csv             # one JSON report object
sensorcheck check before.csv after.csv       # several logs at once
sensorcheck check --json before.csv after.csv > reports.json
sensorcheck sensors log.csv                  # list the sensors and which checks used them
```

With several input files, `--json` writes one JSON array in input order. Each
item has the same fields as a single-log report. The exit code still reflects the
worst verdict, so a script can read the output even if the command exits with 1.
An unreadable input exits with 2 and produces no partial JSON.

Change the temperature levels (warn, fail) and the load rules when your hardware
differs from the defaults:

```bash
sensorcheck check --cpu-temp 95,105 --gpu-hotspot 95,105 --load 90 --drop 10 log.csv
```

### Exit codes

| Code | Meaning |
|---|---|
| 0 | No log reached the `--fail-on` level (default: `fail`) |
| 1 | At least one log did. Use `--fail-on warn` to be stricter, or `--fail-on never` |
| 2 | A file could not be read, or an option was invalid |

## Privacy

SensorCheck only reads the file you give it. It never sends anything anywhere.
HWiNFO logs can include your PC's part names and drive models; the Markdown and
text reports mention sensor and group names from the log, so look over a report
before you post it.

## Limits

- Only HWiNFO CSV logs are supported. The parser accepts Windows-1252 and UTF-8
  files, comma or semicolon separators, and logs that cross midnight.
- Checks rely on HWiNFO's English sensor labels. Logs from HWiNFO in another
  language will mostly come back as "not enough data".
- Temperature levels are rules of thumb, not your part's specification. See
  [docs/checks.md](docs/checks.md#temperatures).
- A part that is throttled for nearly the whole log hides its clock drops; the
  throttling check still reports it.

## What has been tested

| Area | Status |
|---|---|
| Parser, checks and CLI: 73 tests on Python 3.10–3.13, Linux and Windows | VERIFIED in CI |
| Synthetic logs in HWiNFO's layout: Windows-1252, footer rows, crossing midnight | VERIFIED |
| Two real HWiNFO logs from public repositories (Intel desktop and laptop) | PARTIALLY VERIFIED: checked by hand, which led to two fixes; not added to the tests because those files have no license |
| A log written by HWiNFO today, including the footer rows | UNVERIFIED |
| macOS | UNVERIFIED (not in CI) |
| AMD and Intel GPU label variants | UNVERIFIED |

If SensorCheck misreads your log, please open an issue with the output of
`sensorcheck sensors log.csv`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security problems: [SECURITY.md](SECURITY.md).

SensorCheck is not affiliated with HWiNFO or its author.

## License

[MIT](LICENSE)
