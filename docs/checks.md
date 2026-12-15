# Checks

Every finding has a check id, a result (PASS, INFO, WARN or FAIL) and the log
columns it was based on. The overall verdict is the worst result; INFO never
changes it. Columns are matched by their HWiNFO label, so a log only gets the
checks its sensors allow. Run `sensorcheck sensors LOG` to see which columns
each check used.

## Throttling and limits

| Check | Result | Based on |
|---|---|---|
| `critical-temperature` | FAIL if any sample is Yes | `Critical Temperature` flags |
| `thermal-throttling` | WARN if any sample is Yes, FAIL from 5% of samples; INFO if the log has no throttling flags | `Thermal Throttling`, `PROCHOT`, `Thermal Event`, `Running Average Thermal Limit`, `HTC`, `VR Thermal Alert`, `Performance Limit - Thermal` flags |
| `power-limit` | INFO only | `Power Limit Exceeded`, `RAPL`/`PL1`–`PL4`, `PPT`, `TDC`, `EDC`, `Performance Limit - Power` flags |

Flags that are part of normal boosting are ignored: `Max Turbo Limit`,
`Turbo Attenuation`, `Residency State Regulation`, `Reliability Voltage`,
`Max Operating Voltage`, `Performance Limit - Utilization`, the
`Limit Reasons (avg)` summary flags, and Intel's `Electrical Design Point/Other`
and `Max VR Voltage, ICCmax, PL4` flags, which are often set even at idle.

Power limits are reported but never fail a log, because CPUs and GPUs reach
them by design under heavy load. They matter when clocks also drop, and the
clock checks say when that happened.

## Clock drops under load

| Check | Clock | Load |
|---|---|---|
| `cpu-clock-drops` | `Core Clocks (avg)` or `Average Effective Clock` | `Total CPU Usage`, `Total CPU Utility`, `Core Utility (avg)` or `CPU Utility` |
| `gpu-clock-drops` | `GPU Clock` or `GPU Core Clock` | `GPU Core Load`, `GPU Utilization`, `GPU Load` or `GPU D3D Usage` |

A sample is under load when the load column is at least `--load` percent
(default 80). The typical clock is the 90th percentile of the clock across
loaded samples. A drop is a loaded sample more than `--drop` percent (default
15) below that. The result is INFO below 5% of loaded samples, WARN from 5%
and FAIL from 20%. With fewer than 10 loaded samples the check is INFO and
says so. The finding names thermal throttling or a power limit when either
flag was set during a drop.

If a part is throttled for nearly the whole log, the typical clock is itself
the throttled clock and drops are not seen. The throttling check still
catches that case.

## Temperatures

The result uses the highest temperature held for two samples in a row, so a
single-sample spike does not fail a log. When several columns match, the
hottest one is reported. Logs in °F are converted.

| Check | Columns | WARN from | FAIL from | Option |
|---|---|---|---|---|
| `cpu-temperature` | `CPU Package`, `CPU (Tctl/Tdie)`, `CPU Die (average)`, `Core Max`, `CPU` | 90 °C | 100 °C | `--cpu-temp` |
| `gpu-temperature` | `GPU Temperature` | 85 °C | 93 °C | `--gpu-temp` |
| `gpu-hotspot` | `GPU Hot Spot …`, `GPU Junction …` | 100 °C | 110 °C | `--gpu-hotspot` |
| `gpu-memory-temperature` | `GPU Memory Junction …`, `GPU Memory Temperature …` | 100 °C | 110 °C | `--gpu-memory` |
| `drive-temperature` | `Drive Temperature …`, `Drive Airflow Temperature …` | 70 °C | 80 °C | `--drive-temp` |

These defaults are general rules of thumb, not limits for a specific part.
Safe temperatures differ by model: some current desktop CPUs are designed to
hold 95 °C under full load. Check the maker's specification for your part and
pass your own levels, for example `--cpu-temp 95,105`. The throttling flags
come from the hardware itself and are the stronger signal.

## Hardware errors

| Check | Result | Based on |
|---|---|---|
| `hardware-errors` | WARN when the count is higher at the end of the log than at the start | `WHEA …`, `Total Errors`, `Corrected Errors`, `Uncorrected Errors` counters |
| `drive-health` | FAIL for `Drive Failure`, WARN for `Drive Warning` | drive health flags |

## The log itself

| Check | Result | When |
|---|---|---|
| `log-length` | WARN | fewer than 2 samples, or under 60 seconds |
| `log-gaps` | INFO | a gap between samples longer than 5 seconds and 5 times the usual interval |
| `log-rows` | INFO | rows without a readable time were skipped |
