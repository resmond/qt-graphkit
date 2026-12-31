"""Checks on the source of the promoted live-review units (as D88 has them for the operations):
what goes along with a guide script keeps no timer and no animation of its own, and knows other
objects only by what they offer in public."""

import ast
from pathlib import Path

import pytest

WIDGETS = Path(__file__).parents[1] / "src" / "qt_graphkit" / "widgets"
# the files of the scriptpath in the main window (unit 4), the speaking box (6), what a step
# refers to (7) and the options (8)
FILES = (
    "scriptpath.py",
    "path_panel.py",
    "path_bar.py",
    "speaking_box.py",
    "box_leader.py",
    "pointing.py",
    "guide.py",
    "referred.py",
    "options.py",
)
# an agent's own guiding, in guide.py: the loose pointer and the older placing of the box. Not
# promoted, first to retire, and left out here by name
FENCED = ("Pointer", "OwnGuiding")
OLDER_PLACING = ("_place_callout", "_by_place", "_stand", "_least_cover", "_free_spot", "_spot")
# what makes a timer or an animation; the arranger is the one place for those (D89, pattern 6)
MAKES_TIME = (
    "QTimer",
    "QBasicTimer",
    "QTimeLine",
    "QVariantAnimation",
    "QPropertyAnimation",
    "QParallelAnimationGroup",
    "QSequentialAnimationGroup",
    "singleShot",
    "startTimer",
)


def promoted(name: str) -> list[ast.stmt]:
    """What a file holds at its top, without the fenced classes."""
    tree = ast.parse((WIDGETS / name).read_text(encoding="utf-8"))
    return [n for n in tree.body if not (isinstance(n, ast.ClassDef) and n.name in FENCED)]


def own_classes(name: str) -> set[str]:
    tree = ast.parse((WIDGETS / name).read_text(encoding="utf-8"))
    return {n.name for n in tree.body if isinstance(n, ast.ClassDef)}


@pytest.mark.parametrize("name", FILES)
def test_no_file_of_these_units_makes_a_timer_or_an_animation(name):
    found = []
    for top in promoted(name):
        for node in ast.walk(top):
            word = getattr(node, "attr", None) or getattr(node, "id", None)
            if word in MAKES_TIME:
                found.append(f"{name}:{node.lineno}: {word}")
    assert not found, found


@pytest.mark.parametrize("name", FILES)
def test_no_file_of_these_units_reads_a_private_attribute_of_another_object(name):
    own, found = own_classes(name), []
    for top in promoted(name):
        for node in ast.walk(top):
            if not isinstance(node, ast.Attribute) or not node.attr.startswith("_"):
                continue
            if node.attr.startswith("__") and node.attr.endswith("__"):
                continue
            whose = node.value
            mine = isinstance(whose, ast.Name) and whose.id in ("self", "cls", *own)
            if not mine:
                found.append(f"{name}:{node.lineno}: {ast.unparse(node)}")
    assert not found, found


def test_the_agents_own_guiding_is_fenced_together_and_keeps_its_old_names():
    source = (WIDGETS / "guide.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    tops = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    fence, display = tops["OwnGuiding"], tops["GuideDisplay"]
    assert tops["Pointer"].end_lineno < fence.lineno < display.lineno  # together, the pointer first
    begins = source.index("# An agent's own guiding: not promoted, first to retire")
    assert begins < source.index("class Pointer(") and "class OwnGuiding" in source[begins:]
    inside = {n.name for n in fence.body if isinstance(n, ast.FunctionDef)}
    assert set(OLDER_PLACING) <= inside
    outside = {n.name for n in display.body if isinstance(n, ast.FunctionDef)}
    assert not set(OLDER_PLACING) & outside
    # "callout_box" and "avatar" are names of the fenced code only
    for top in tree.body:
        if isinstance(top, ast.ClassDef) and top.name in FENCED:
            continue
        for node in ast.walk(top):
            word = getattr(node, "attr", None) or getattr(node, "id", None)
            assert word not in ("callout_box", "avatar"), f"guide.py:{node.lineno}: {word}"


def test_the_old_names_are_gone_from_the_units_files():
    """One name: it is the speaking box. No module, class or attribute of these files is called
    after an avatar or a callout, but for the fenced code and the guide's own verb ``callout``
    (``graphkit_core.guide.Display``), by which an agent says something."""
    assert not (WIDGETS / "avatar.py").exists() and not (WIDGETS / "options_bubble.py").exists()
    found = []
    for name in FILES:
        for top in promoted(name):
            for node in ast.walk(top):
                words = [getattr(node, k, None) for k in ("attr", "id", "name", "arg")]
                for word in filter(None, words):
                    low = word.lower()
                    if ("avatar" in low or "callout" in low) and word not in ALLOWED:
                        found.append(f"{name}:{node.lineno}: {word}")
    assert not found, found


# the Display protocol's verb, the fenced placing that the display still calls, and the face of
# the small form (``voice_mark.AvatarFace``: unit 3, as it is)
ALLOWED = ("callout", "_place_callout", "AvatarFace")
