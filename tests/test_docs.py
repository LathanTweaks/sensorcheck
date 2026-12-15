from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_every_check_is_documented() -> None:
    source = (ROOT / "src" / "sensorcheck" / "checks.py").read_text(encoding="utf-8")
    used = set(re.findall(r'Finding\(\s*"([a-z-]+)"', source))
    used |= set(re.findall(r'^\s*"([a-z]+-[a-z-]+)",$', source, re.MULTILINE))
    docs = (ROOT / "docs" / "checks.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"^\| `([a-z-]+)` \|", docs, re.MULTILINE))
    assert used, "no check ids found"
    assert used == documented
