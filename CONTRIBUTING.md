# Contributing to SensorCheck

Thanks for helping. The most useful contributions are:

1. **Logs SensorCheck misreads.** Open an issue with the output of
   `sensorcheck sensors log.csv` and what you expected.
2. **Sensor labels it misses**, for example from AMD or Intel graphics cards.
3. **Better thresholds**, with a link to the maker's specification.

## Set up

```bash
git clone https://github.com/LathanTweaks/sensorcheck
cd sensorcheck
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e . pytest ruff mypy
```

## Before you open a pull request

```bash
ruff check .
ruff format --check .
mypy
pytest
```

All of these run in CI, with the tests on Linux, Windows and macOS.

## Adding or changing a check

- Checks live in `src/sensorcheck/checks.py`. Describe the result in plain
  English: what happened, when, and which sensor shows it.
- Do not overstate. A rule of thumb must be called one.
- Add the check id to `docs/checks.md` (a test checks this) and tests.

## Test logs

- The logs in `tests/fixtures/` are made up by `tests/fixtures/generate.py`.
  Change the script, run it from the repository root, and commit both. A test
  checks that they match.
- Only add a real log if you made it yourself and agree to license it under
  this project's MIT license. Remove anything identifying first.

## Releases

Maintainers bump `__version__` in `src/sensorcheck/__init__.py`, move the
changelog entries under the new version, and push a `vX.Y.Z` tag. The release
workflow builds the package and creates the GitHub release.
