import os

# Headless Qt for tests and CI.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402 - after the platform is set


@pytest.fixture(autouse=True)
def choices_at_once(monkeypatch):
    """A test presses a callout's choice as soon as it is there."""
    from qt_graphkit.widgets.speaking_box import SpeakingBox

    monkeypatch.setattr(SpeakingBox, "deaf_ms", 0)
