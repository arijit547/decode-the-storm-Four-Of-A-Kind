# Project Instructions — Decode the Storm

## Tech Stack
- **Language:** Python 3.9+ (`from __future__ import annotations` for PEP 604 `|` union syntax)
- **Simulation Engine:** `skyfleet/` (deterministic v2.1.0, 240 ticks on `1000 x 1000` map)
- **Optional Dependency:** `numpy` (pre-installed on judging host; IO/ctypes/testing submodules blocked)
- **Viewer:** Offline HTML5 canvas replay console (`viewer/index.html`)

## Hard Rules (Contest Compliance)
- **NEVER modify** `skyfleet/`, `scenarios/`, or `run.py` (judging runs only your single `.py` file against organizer copies).
- **Single-file deliverable:** All controller code and helpers live in `<team_code>.py` defining `class SkyFleetController` (`select_fleet`, `__init__`, `decide`).
- **Stateless `select_fleet()`:** `select_fleet(self, config)` runs on a temporary instance; `__init__(self, config)` runs on a **fresh** instance with finalized `config["drones"]`.
- **Plain `list` returns:** `select_fleet()` returns `list[dict] | None`; `decide()` returns `list[dict]`. Returning a `tuple` or non-`list` causes a fatal `0.0` score on that map.

## Sandbox Constraints (`skyfleet/security.py`)
- **Allowed imports ONLY:** `__future__`, `math`, `heapq`, `collections`, `itertools`, `statistics`, `random`, `dataclasses`, `typing`, `functools`, `bisect`, `copy`, `enum`, `json`, `numpy` (no `ctypeslib`, `f2py`, `distutils`, `testing`, `npyio`, `np.load/save/...`), and `skyfleet.helpers` (`from skyfleet.helpers import ...` or `import skyfleet.helpers as h`; bare `import skyfleet.helpers` is rejected).
- **Disallowed imports:** `time`, `os`, `sys`, `subprocess`, `socket`, `io`, `pathlib`, `inspect`, etc. Do NOT use wall-clock checks in `decide()`; use deterministic operation caps instead.
- **Blocked names on `ast.Load`:** `open`, `eval`, `exec`, `compile`, `__import__`, `breakpoint`, `globals`, `locals`, `memoryview`, `setattr`, `delattr`, `SystemExit`, `KeyboardInterrupt`, `BaseException`. (Use `frontier = []`, never `open = []`; use `except Exception:`, never `except BaseException:`.)
- **Timing limits:** `load + draft + init <= 5,000 ms` CPU; `decide()` total `<= 30,000 ms` CPU (`125 ms/tick` avg); single tick `<= 2,000 ms` wall clock.

## Commands (Windows: `py`, macOS/Linux: `python3`)
- **Score all 4 public maps:** `py run.py --bot <file>.py --all --no-snapshots`
- **Mandatory pre-submission check:** `py run.py --bot <file>.py --check --all`
- **Run Viewer v2:** `py run.py --bot <file>.py --scenario pub_01_valley_ops --view`
- **Export Compare-Mode replay:** `py run.py --bot <file>.py --scenario pub_01_valley_ops --save-replay viewer/v1.json`
- **Unit & synthetic stress tests:** `py -m pytest tests/ -v`

## Project Structure
- `bot.py` — Starter baseline controller (`151.51` public aggregate)
- `run.py` — Runner, AST sandbox loader, determinism checker, replay server
- `skyfleet/` — Immutable engine (`engine.py`), scoring (`scoring.py`), helpers (`helpers.py`), AST security (`security.py`), action/draft validator (`validator.py`)
- `scenarios/` — 4 public maps (`pub_01..04`); 7 unseen private maps determine 60% of Final Round
- `analysis/` — Source-linked requirements, edge cases, architecture, council verdict, traceability, eval loop
- `docs/superpowers/plans/` — Bite-sized TDD implementation plan
- `tests/` — Pytest unit tests + synthetic 7-private-map adversarial benchmark suite

## Conventions
- Determinism: fixed seed `random.Random(seed)` in `__init__` and explicit tie-breakers (`order["id"]`, `drone["id"]`). Never iterate unsorted sets for tie-sensitive decisions.
- Never claim a change works without fresh `py run.py --bot <file>.py --check --all` and `py -m pytest` output.
