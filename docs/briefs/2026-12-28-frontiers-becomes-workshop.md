---
id: brief-2026-12-28-frontiers-becomes-workshop
kind: brief
track: T2
status: in-progress
read_first:
  - CLAUDE.md
  - ~/src/graphkit-core/docs/briefs/2026-12-28-frontiers-becomes-workshop.md
  - ~/projects/cadcam-kg/build/docs/glossary.md
  - docs/glossary.md
  - docs/decisions.md
  - src/qt_graphkit/widgets/explorer_foot.py
---
# Brief: Frontiers becomes Workshop, in this repository's words

**Acting repository:** qt-graphkit. **Second of three.** Start it when graphkit-core's brief of the same name is done
(`read_first`); read its closing note first, it lists what this brief must do. qt-graphkit-app's brief comes last and
does not wait on this one.

## Why
On 2026-12-28 the owner took the word Frontier back for work at the leading edge (cadcam-kg glossary, set Maturity).
The Explorer's section that gathers unfinished work, called Frontiers since D82, is now **Workshop**. graphkit-core has
renamed the section and keeps the old names as aliases until the app has followed. This is a rename only.

## What to change here
1. **`docs/glossary.md`:** the entry Frontiers becomes Workshop, with the same meaning. Its "avoid" list gains
   Frontiers, and says in a few words that Frontier now means leading-edge work.
2. **`src/qt_graphkit/widgets/explorer_foot.py`:** the docstring names the sections; say Workshop.
3. **Anything else that names the section.** Search the source, tests and current documents for "frontier" in any
   case. At the time of writing there was nothing beyond the two above and D82. If this repository uses any of
   graphkit-core's old names (`Frontier`, `FRONTIERS`, `frontier_rows`, `frontiers=`, the acts `open-frontier` and
   `choose-frontier`), move to the new ones.
4. **A new decision entry** in `docs/decisions.md`, short: the section is called Workshop, why, and that D82's points 5
   and 6 are read with Workshop for Frontiers from now on. **D82 itself is not edited**; a dated entry keeps its words.

## What to leave alone
- Closed briefs and dated decision entries.
- The word Frontier in its new meaning: nothing here needs it yet.

## Done when
1. No current source, test or glossary line in this repository calls the section Frontiers.
2. Tests, lint, format check and import contracts pass.
3. The decision entry is written and the brief is marked done with `closed_by`.
