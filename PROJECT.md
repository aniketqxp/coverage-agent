# Coverage Agent

A loop that measures test coverage, has a writer propose tests, and keeps them only if coverage rises and nothing breaks. It runs on a small bundled toy module.

## Run and check

- Run: `py -3.13 main.py` runs the free offline demo. More commands are in `SCRATCHPAD.md`.
- Check: `python scripts/check.py`. It runs the demo and the tests, without any paid API. Work joins only if nothing here that passes today stops passing.

## Where things live

- Current version: this public repo. Every task starts from it, and finished work goes straight into it.
- Old unsorted changes: kept privately by the owner, not in this repo.
- Data: No stored data. The Taiga checkout in `.local/` stays on this computer and is not in Git.

## Decisions

- 2026-12-31: Five separate lines of work (toy loop, transfer experiment, demo pages, mutant replay, quality gate) were joined into one version.

## Tried, not kept

- Running directly against Taiga. That path was removed; the earlier version is commit 622316b.
