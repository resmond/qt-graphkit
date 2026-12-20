"""The styling ratchet (D69, 2026-12-20): hard-coded styling in ``src/qt_graphkit`` - colours,
pixel sizes, margins and spacing, corner radii, counted per file and kind by real value
(``graphkit_core.mwidget.hard_coded``, round 2: a literal, not a token; the night hook still
counts every padding, margin and radius line) - may fall, never rise.

Use design's tokens (``graphkit_core.mwidget.design``: colour roles, space, radius, BORDER, px)
instead of a literal. When a count falls, lower the baseline with
``uv run python tests/test_styling_ratchet.py``.
"""

import warnings
from pathlib import Path

from graphkit_core.mwidget import hard_coded as H

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
BASELINE = ROOT / "tests" / "styling_baseline.json"
LOWER = "uv run python tests/test_styling_ratchet.py"


def test_no_file_gains_hard_coded_styling():
    r = H.compare(H.load(BASELINE), H.count_tree(SRC))
    rose = H.report(H.Ratchet(rises=r.rises))
    assert r.held, f"hard-coded styling rose (use design's tokens instead):\n{rose}"
    if r.falls:
        fell = H.report(H.Ratchet(falls=r.falls))
        hint = f"hard-coded styling fell - lower the baseline ({LOWER}):\n{fell}"
        warnings.warn(hint, stacklevel=1)


if __name__ == "__main__":  # lower (or write) the baseline from the source as it is
    H.main([str(SRC), "--baseline", str(BASELINE), "--write"])
