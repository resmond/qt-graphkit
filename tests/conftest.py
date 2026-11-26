import os

# Headless Qt for tests and CI.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
