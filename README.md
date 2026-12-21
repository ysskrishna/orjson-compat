# Orjson Compat

[![CI](https://github.com/ysskrishna/orjson-compat/actions/workflows/ci.yml/badge.svg)](https://github.com/ysskrishna/orjson-compat/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/orjson-compat)](https://pypi.org/project/orjson-compat/)
[![Context7](https://img.shields.io/badge/Context7-docs-18181B)](https://context7.com/ysskrishna/orjson-compat)
[![Ask DeepWiki](https://img.shields.io/badge/DeepWiki-ask-18181B)](https://deepwiki.com/ysskrishna/orjson-compat)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/ysskrishna/orjson-compat/blob/main/LICENSE)
[![Author site](https://img.shields.io/badge/author-ysskrishna.space-informational)](https://ysskrishna.space)

The [orjson](https://github.com/ijl/orjson) 3.x API in pure Python, built on the standard library `json` module. Change one import and get off orjson's native code without rewriting your call sites.

On 10 Dec 2026 Trail of Bits and OpenAI disclosed unpatched critical vulnerabilities in orjson 3.10.6 through 3.13.0: code execution when serializing untrusted data, and a key-cache bug that lets one request rewrite what a later request decodes ([Trail of Bits](https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/)). The maintainer has not responded. The advice is to move to the standard library `json` or `jiter`, or to the temporary fork `meteorjson` (maintained until 31 May 2027) while you plan a longer migration.

Moving to `json` is not a search-and-replace: orjson returns `bytes`, takes `OPT_*` flags instead of `sort_keys`/`indent`, serializes datetimes, UUIDs, dataclasses and enums natively, rejects NaN on input and writes `null` for it on output. Orjson Compat keeps all of that, byte for byte, so the long-term move off the fork is one import.

| Option | Native code | Same API | Maintained past May 2027 |
|---|---|---|---|
| orjson 3.13.0 | yes (vulnerable) | yes | unknown |
| meteorjson | yes (patched fork) | yes | security fixes promised until 31 May 2027 |
| stdlib `json` | no | no (rewrite call sites) | yes |
| **Orjson Compat** | **no** (stdlib `json`) | **yes** | small pure-Python package; no promise beyond that |

If you need orjson's speed, use meteorjson now and plan your next step; Orjson Compat is for code where memory safety and an unchanged API matter more than throughput (see **Speed** below).

## Features

- `dumps` returns compact UTF-8 `bytes`; NaN and Infinity become `null`; float formatting follows orjson (`1e+16`, `0.00001`, `1e-7`).
- `str`, `int` (64-bit range, `OPT_STRICT_INTEGER` for 53-bit), `float`, `bool`, `None`, `dict`, `list`, `tuple`, subclasses of `str`/`int`/`dict`/`list` (float subclasses are refused, as in orjson), `dataclass` (field order kept even with `OPT_SORT_KEYS`), `datetime`/`date`/`time`, `uuid.UUID`, `enum.Enum`, `Fragment`, `default=`.
- Options: `OPT_APPEND_NEWLINE`, `OPT_INDENT_2`, `OPT_NAIVE_UTC`, `OPT_NON_STR_KEYS`, `OPT_OMIT_MICROSECONDS`, `OPT_PASSTHROUGH_DATACLASS`, `OPT_PASSTHROUGH_DATETIME`, `OPT_PASSTHROUGH_SUBCLASS`, `OPT_SERIALIZE_NUMPY` (C-contiguous arrays of bool, int, uint, float16/32/64 and datetime64, and NumPy scalars; float32 keeps orjson's float32 digits), `OPT_SORT_KEYS`, `OPT_STRICT_INTEGER`, `OPT_UTC_Z`, with orjson's integer values.
- `loads` accepts `bytes`, `bytearray`, `memoryview` and `str`; rejects NaN/Infinity, invalid UTF-8, unpaired surrogate escapes (`"\ud800"`), a BOM, numbers that overflow to infinity and nesting over 1024; decodes integers beyond 64 bits as floats, as orjson does.
- `dumps` refuses nesting over 254 levels, as orjson does.
- `JSONEncodeError` is a `TypeError`; `JSONDecodeError` is a `json.JSONDecodeError`/`ValueError`.
- The Trail of Bits cache-poisoning payload decodes correctly (there is no key cache).
- `orjson-compat audit` finds imports, `OPT_*` flags, dependency lines and lockfiles that resolve orjson, and exits 1 while any remain, so it works as a CI gate.
- `orjson_compat.install()` makes a later `import orjson` in the same process resolve to this package.

Tested byte for byte against orjson 3.13.0 on 4,000 random documents across 11 option sets, 1,000 non-string-key documents, 2,000 decode round trips and NumPy float32/float16/float64/int/datetime64 arrays (`tests/test_differential.py`), on Python 3.10 to 3.14 (orjson 3.13.0 has no Python 3.9 build, so 3.9 runs the non-differential tests only).

## Installation

Python 3.9 or newer. No runtime dependencies.

```bash
pip install orjson-compat
```

Remove `orjson` from your own dependency list too.

## Usage

```python
import orjson_compat as orjson   # was: import orjson

orjson.dumps({"b": 1, "a": [1, 2]}, option=orjson.OPT_SORT_KEYS)  # b'{"a":[1,2],"b":1}'
orjson.loads(b'{"admin":false}')
```

Find and rewrite orjson in a project:

```bash
orjson-compat audit .          # imports, OPT_ flags used, requirements/pyproject lines, lockfiles that resolve orjson
orjson-compat audit . --fix    # rewrite 'import orjson' / 'from orjson import' to orjson_compat
```

Exit code is 1 while orjson is still referenced, so `orjson-compat audit .` works as a CI gate.

`--fix` only rewrites `import orjson`, `import orjson as x` and `from orjson import ...` lines in `.py` files; it does not edit dependency files or lockfiles. It never follows symlinks, skips files that are not valid UTF-8 (reported as "not fixed"), keeps CRLF/LF line endings and file permissions, and writes each file atomically. It matches lines, not syntax, so an `import orjson` line inside a multi-line string is rewritten too: review the diff before committing. Lockfiles checked: `uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock`, `pylock.toml`. For transitive users, see `uv tree --invert --package orjson`.

Dependencies that import orjson:

```python
import orjson_compat
orjson_compat.install()   # call before anything imports orjson
```

After this, `import orjson` anywhere in the process (your code or a dependency's) gets this package. With uv, also add `exclude-dependencies = ["orjson"]` under `[tool.uv]` so the native wheel is not installed at all.

What `install()` does and does not do:

- It only sets `sys.modules["orjson"]`. It does not download, patch files or touch `site-packages`.
- If the real orjson is already in `sys.modules` it returns `False` and changes nothing; `install(force=True)` swaps the entry, but modules that already ran `import orjson` keep the native module. Call it first thing in your entry point.
- `orjson.__version__` becomes this package's version, and `importlib.metadata.version("orjson")` still reports whatever is installed (or fails if nothing is). Libraries that gate on those may behave differently.
- It is process-wide. Test the dependencies that use orjson (for example your web framework's JSON response class) after installing it.

### Speed

It is slower than orjson, and `dumps` is slower than the standard library too, because the encoder is written in Python to match orjson's output byte for byte. On a 20,000-object list (Python 3.13, one Linux box, 15 Dec 2026): `dumps` about 65 ms vs 16 ms for `json.dumps` and 2.5 ms for orjson; `loads` about 30 ms vs 15 ms for `json.loads` and 13 ms for orjson. Measure your own workload before switching a hot path.

### Known differences

- **Nesting on Python 3.9-3.11.** The standard library parser stops near 1,000 levels there, so documents nested 996-1,024 deep that orjson accepts are rejected. Python 3.12+ matches orjson's 1,024.
- **UTC offsets with seconds** (historic LMT zones) are written rounded to whole minutes, as orjson does; `isoformat()` would keep the seconds.
- **`datetime.time` microseconds.** orjson 3.13.0 writes `time(18, 7, 25, 95978)` as `"18:07:25.95978"` (leading zero dropped). Orjson Compat writes the correct ISO 8601 `"18:07:25.095978"`.
- NumPy: unsupported dtypes, 0-d and non-contiguous arrays go to `default=` or raise, as in orjson, but the error message text differs. Big-endian arrays and `datetime64` values outside Python's `datetime` range are not tested.
- Error message texts are close to orjson's but not identical.

## Development

From a clone of this repository:

```bash
git clone https://github.com/ysskrishna/orjson-compat.git
cd orjson-compat
python -m pip install .
```

```bash
python -m pip install pytest numpy
# orjson 3.13.0 is the byte-level reference. It has no Python 3.9 build; skip it there.
python -m pip install "orjson==3.13.0"
PYTHONPATH=src python -W error -m pytest -q
```

CI runs that command on Python 3.9, 3.10, 3.11, 3.12, 3.13 and 3.14. The differential tests skip themselves when orjson is not installed.

## Project links

- [Source code](https://github.com/ysskrishna/orjson-compat)
- [PyPI package](https://pypi.org/project/orjson-compat/)
- [Issue tracker](https://github.com/ysskrishna/orjson-compat/issues)
- [Changelog](CHANGELOG.md)

## Built and maintained by

Orjson Compat is built and maintained by:

| | Name | GitHub | Role |
|---|------|--------|------|
| <img src="https://github.com/ysskrishna.png?size=120" width="60" height="60" alt="Y. Siva Sai Krishna"> | **Y. Siva Sai Krishna** | [@ysskrishna](https://github.com/ysskrishna) | Creator |

## Changelog

See [CHANGELOG](CHANGELOG.md) for release history.

## Support

If you find this tool helpful:

- ⭐ Star the repository
- 🐛 [Report issues](https://github.com/ysskrishna/orjson-compat/issues)
- 🔀 Submit pull requests
- 💝 [Sponsor on GitHub](https://github.com/sponsors/ysskrishna)

## License

MIT © [Y. Siva Sai Krishna](https://github.com/ysskrishna) - see [LICENSE](LICENSE) for details.

---

<p align="left">
  <a href="https://github.com/ysskrishna">Author's GitHub</a> •
  <a href="https://linkedin.com/in/ysskrishna">Author's LinkedIn</a> •
  <a href="https://ysskrishna.space">Author's site</a> •
  <a href="https://github.com/ysskrishna/orjson-compat/issues">Report Issues</a>
</p>
