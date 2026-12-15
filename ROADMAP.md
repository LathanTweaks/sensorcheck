# Roadmap

This is a plan, not a promise. Open an issue to discuss any item.

## Next (0.2)

- Test against more real logs: AMD CPUs, AMD and Intel GPUs, laptops.
  Contributed logs are only added to the tests with the owner's permission.
- Read HWiNFO logs in other languages by matching units and sensor groups as
  well as labels.
- A `--since` and `--until` option to check only part of a log.

## Later

- Compare two logs of the same PC (before and after a cooling or settings change).
- Read GPU-Z and other common sensor log formats.
- An HTML report with charts of the problem periods.

## Not planned

- Live monitoring. HWiNFO and other tools already do this well.
- Changing any system setting. SensorCheck only reads log files.
