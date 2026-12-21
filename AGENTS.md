# Working in Orjson Compat

## Scope

Orjson Compat is a pure-Python implementation of the orjson 3.x API on the
standard library `json` module, plus a small CLI that finds and rewrites
`import orjson` lines. It has no runtime dependencies. Python 3.9 or newer.

Match orjson 3.13.0 output bytes for the types and options listed in the
README. Do not add native extensions, optional speed backends, or a second
encoder. Known differences (time microseconds, deep nesting on Python 3.9
through 3.11, error message text, untested NumPy edges) stay documented in
the README; do not silently "fix" a difference that orjson itself has.

## Architecture

- `src/orjson_compat/__init__.py` is the public module: `dumps`, `loads`,
  option constants, `Fragment`, `JSONEncodeError`, `JSONDecodeError`,
  `install`, and `__version__`. `__version__` must match
  `project.version` in `pyproject.toml`.
- `dumps` walks values in Python so float formatting, dataclass field order,
  datetime offsets and NumPy float32 digits match orjson. `loads` uses
  `json.loads` with custom int, float and constant parsers, then rejects
  nesting over 1024 and unpaired surrogate escapes.
- `install()` only assigns `sys.modules["orjson"]`. It does not download
  anything or edit site-packages. If a real orjson is already in
  `sys.modules` it returns `False` unless `force=True`.
- `src/orjson_compat/audit.py` is the `orjson-compat` console script and
  `python -m orjson_compat`. `scan` reports imports, `OPT_*` names,
  dependency lines and lockfiles. `--fix` rewrites import lines in `.py`
  files only: no symlinks, UTF-8 only, original newlines and mode, atomic
  replace. Exit code is 1 while any orjson reference remains.
- `src/orjson_compat/__main__.py` calls `audit.main`.

## Checks

From a checkout:

```bash
python -m pip install pytest numpy "orjson==3.13.0"
PYTHONPATH=src python -W error -m pytest -q
```

orjson 3.13.0 has no Python 3.9 wheel. On 3.9, install pytest and numpy only;
`tests/test_differential.py` skips when orjson is missing.
`tests/test_regressions.py` hard-codes expected bytes and does not need orjson.

CI (`.github/workflows/ci.yml`) runs the same pytest command on Python 3.9,
3.10, 3.11, 3.12, 3.13 and 3.14, and installs orjson only on 3.10 and newer.
Warnings are errors (`filterwarnings = error` and `python -W error`).

Do not add tests for a change unless the behavior is core to byte
compatibility or the audit rewrite. Do not change product behavior to make a
test pass.

## Releases

The package version lives in `pyproject.toml` and in `__version__`. They must
be the same. Notes for a shipped version go under `## [X.Y.Z] - YYYY-MM-DD`
in `CHANGELOG.md`. Unreleased work stays under `## [Unreleased]`.

`.github/workflows/publish.yml` runs only on tags matching `vX.Y.Z`. It
refuses a tag that is not an ancestor of `main` or whose name does not match
`project.version` and `__version__`, runs the tests, builds an sdist and
wheel, and publishes to PyPI through the `pypi` GitHub environment with a
trusted publisher. Do not tag or publish from a branch push. Do not retag a
release to repair it.

Vulnerability reports go through GitHub advisory reporting for this repository.
See `SECURITY.md`.
