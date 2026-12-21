# orjson-compat

The [orjson](https://github.com/ijl/orjson) 3.x API in pure Python, built on the standard library `json` module. Change one import and get off orjson's native code without rewriting your call sites.

```python
import orjson_compat as orjson   # was: import orjson

orjson.dumps({"b": 1, "a": [1, 2]}, option=orjson.OPT_SORT_KEYS)  # b'{"a":[1,2],"b":1}'
orjson.loads(b'{"admin":false}')
```

## Why

On 10 Dec 2026 Trail of Bits and OpenAI disclosed unpatched critical vulnerabilities in orjson 3.10.6 through 3.13.0: code execution when serializing untrusted data, and a key-cache bug that lets one request rewrite what a later request decodes ([Trail of Bits](https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/)). The maintainer has not responded. The advice is to move to the standard library `json` or `jiter`, or to the temporary fork `meteorjson` (maintained until 31 May 2027) while you plan a longer migration.

Moving to `json` is not a search-and-replace: orjson returns `bytes`, takes `OPT_*` flags instead of `sort_keys`/`indent`, serializes datetimes, UUIDs, dataclasses and enums natively, rejects NaN on input and writes `null` for it on output. orjson-compat keeps all of that, byte for byte, so the long-term move off the fork is one import.

| Option | Native code | Same API | Maintained past May 2027 |
|---|---|---|---|
| orjson 3.13.0 | yes (vulnerable) | yes | unknown |
| meteorjson | yes (patched fork) | yes | security fixes promised until 31 May 2027 |
| stdlib `json` | no | no (rewrite call sites) | yes |
| **orjson-compat** | **no** (stdlib `json`) | **yes** | small pure-Python package; no promise beyond that |

If you need orjson's speed, use meteorjson now and plan your next step; orjson-compat is for code where memory safety and an unchanged API matter more than throughput (see **Speed** below).

## Install

```bash
pip install orjson-compat
```

No dependencies. Python 3.9+. Remember to remove `orjson` from your own dependency list too.

## Find and fix orjson in a project

```bash
orjson-compat audit .          # imports, OPT_ flags used, requirements/pyproject lines, lockfiles that resolve orjson
orjson-compat audit . --fix    # rewrite 'import orjson' / 'from orjson import' to orjson_compat
```

Exit code is 1 while orjson is still referenced, so `orjson-compat audit .` works as a CI gate.

`--fix` only rewrites `import orjson`, `import orjson as x` and `from orjson import ...` lines in `.py` files; it does not edit dependency files or lockfiles. It never follows symlinks, skips files that are not valid UTF-8 (reported as "not fixed"), keeps CRLF/LF line endings and file permissions, and writes each file atomically. It matches lines, not syntax, so an `import orjson` line inside a multi-line string is rewritten too: review the diff before committing. Lockfiles checked: `uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock`, `pylock.toml`. For transitive users, see `uv tree --invert --package orjson`.

## Dependencies that import orjson

```python
import orjson_compat
orjson_compat.install()   # call before anything imports orjson
```

After this, `import orjson` anywhere in the process (your code or a dependency's) gets orjson_compat. With uv, also add `exclude-dependencies = ["orjson"]` under `[tool.uv]` so the native wheel is not installed at all.

What `install()` does and does not do:

- It only sets `sys.modules["orjson"]`. It does not download, patch files or touch `site-packages`.
- If the real orjson was already imported it returns `False` and changes nothing; `install(force=True)` swaps the entry, but modules that already ran `import orjson` keep the native module. Call it first thing in your entry point.
- `orjson.__version__` becomes orjson-compat's version, and `importlib.metadata.version("orjson")` still reports whatever is installed (or fails if nothing is). Libraries that gate on those may behave differently.
- It is process-wide. Test the dependencies that use orjson (for example your web framework's JSON response class) after installing it.

## What matches orjson

Tested byte for byte against orjson 3.13.0 on 4,000 random documents across 11 option sets, 1,000 non-string-key documents, 2,000 decode round trips and NumPy float32/float16/float64/int/datetime64 arrays (`tests/test_differential.py`), on Python 3.10 to 3.14 (orjson 3.13.0 has no Python 3.9 build, so 3.9 runs the non-differential tests only):

- `dumps` returns compact UTF-8 `bytes`; NaN and Infinity become `null`; float formatting follows orjson (`1e+16`, `0.00001`, `1e-7`).
- `str`, `int` (64-bit range, `OPT_STRICT_INTEGER` for 53-bit), `float`, `bool`, `None`, `dict`, `list`, `tuple`, subclasses of `str`/`int`/`dict`/`list` (float subclasses are refused, as in orjson), `dataclass` (field order kept even with `OPT_SORT_KEYS`), `datetime`/`date`/`time`, `uuid.UUID`, `enum.Enum`, `Fragment`, `default=`.
- Options: `OPT_APPEND_NEWLINE`, `OPT_INDENT_2`, `OPT_NAIVE_UTC`, `OPT_NON_STR_KEYS`, `OPT_OMIT_MICROSECONDS`, `OPT_PASSTHROUGH_DATACLASS`, `OPT_PASSTHROUGH_DATETIME`, `OPT_PASSTHROUGH_SUBCLASS`, `OPT_SERIALIZE_NUMPY` (C-contiguous arrays of bool, int, uint, float16/32/64 and datetime64, and NumPy scalars; float32 keeps orjson's float32 digits), `OPT_SORT_KEYS`, `OPT_STRICT_INTEGER`, `OPT_UTC_Z`, with orjson's integer values.
- `loads` accepts `bytes`, `bytearray`, `memoryview` and `str`; rejects NaN/Infinity, invalid UTF-8, unpaired surrogate escapes (`"\ud800"`), a BOM, numbers that overflow to infinity and nesting over 1024; decodes integers beyond 64 bits as floats, as orjson does.
- `dumps` refuses nesting over 254 levels, as orjson does.
- `JSONEncodeError` is a `TypeError`; `JSONDecodeError` is a `json.JSONDecodeError`/`ValueError`.
- The Trail of Bits cache-poisoning payload decodes correctly (there is no key cache).

## Known differences

- **Speed.** It is slower than orjson, and `dumps` is slower than the standard library too, because the encoder is written in Python to match orjson's output byte for byte. On a 20,000-object list (Python 3.13, one Linux box, 15 Dec 2026): `dumps` about 65 ms vs 16 ms for `json.dumps` and 2.5 ms for orjson; `loads` about 30 ms vs 15 ms for `json.loads` and 13 ms for orjson. Measure your own workload before switching a hot path.
- **Nesting on Python 3.9-3.11.** The standard library parser stops near 1,000 levels there, so documents nested 996-1,024 deep that orjson accepts are rejected. Python 3.12+ matches orjson's 1,024.
- **UTC offsets with seconds** (historic LMT zones) are written rounded to whole minutes, as orjson does; `isoformat()` would keep the seconds.
- **`datetime.time` microseconds.** orjson 3.13.0 writes `time(18, 7, 25, 95978)` as `"18:07:25.95978"` (leading zero dropped). orjson-compat writes the correct ISO 8601 `"18:07:25.095978"`.
- NumPy: unsupported dtypes, 0-d and non-contiguous arrays go to `default=` or raise, as in orjson, but the error message text differs. Big-endian arrays and `datetime64` values outside Python's `datetime` range are not tested.
- Error message texts are close to orjson's but not identical.

## License

MIT
