"""Double-click this launcher from a checkout with Python and Tk installed."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from sensorcheck.gui import main  # noqa: E402

raise SystemExit(main())
