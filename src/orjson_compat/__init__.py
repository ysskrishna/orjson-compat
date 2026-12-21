"""orjson-compat: the orjson 3.x API in pure Python, on top of the standard library json module.

Swap `import orjson` for `import orjson_compat as orjson` and keep your code. Output bytes match
orjson for the types and options listed in the README. No native code, so none of
orjson's unpatched memory-safety or key-cache bugs (Trail of Bits, 10 Dec 2026).
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import enum
import json as _json
import math
import re
import sys
import uuid
from typing import Any, Callable, Optional

__all__ = [
    "dumps", "loads", "Fragment", "JSONDecodeError", "JSONEncodeError", "install",
    "OPT_APPEND_NEWLINE", "OPT_INDENT_2", "OPT_NAIVE_UTC", "OPT_NON_STR_KEYS",
    "OPT_OMIT_MICROSECONDS", "OPT_PASSTHROUGH_DATACLASS", "OPT_PASSTHROUGH_DATETIME",
    "OPT_PASSTHROUGH_SUBCLASS", "OPT_SERIALIZE_DATACLASS", "OPT_SERIALIZE_NUMPY",
    "OPT_SERIALIZE_UUID", "OPT_SORT_KEYS", "OPT_STRICT_INTEGER", "OPT_UTC_Z",
]
__version__ = "1.0.1"

OPT_INDENT_2 = 1
OPT_NAIVE_UTC = 2
OPT_NON_STR_KEYS = 4
OPT_OMIT_MICROSECONDS = 8
OPT_SERIALIZE_NUMPY = 16
OPT_SORT_KEYS = 32
OPT_STRICT_INTEGER = 64
OPT_UTC_Z = 128
OPT_PASSTHROUGH_SUBCLASS = 256
OPT_PASSTHROUGH_DATETIME = 512
OPT_APPEND_NEWLINE = 1024
OPT_PASSTHROUGH_DATACLASS = 2048
OPT_SERIALIZE_DATACLASS = 0
OPT_SERIALIZE_UUID = 0
_ALL_OPTS = 4095

_MAX_DEPTH = 254
_I64_MIN, _U64_MAX = -(2 ** 63), 2 ** 64 - 1
_I53 = 2 ** 53 - 1


class JSONEncodeError(TypeError):
    """Raised by dumps(). A subclass of TypeError, as in orjson."""


class JSONDecodeError(_json.JSONDecodeError):
    """Raised by loads(). A subclass of json.JSONDecodeError and ValueError, as in orjson."""


class Fragment:
    """Already-serialized JSON, inserted into the output as is (orjson.Fragment)."""

    __slots__ = ("contents",)

    def __init__(self, contents):
        if isinstance(contents, str):
            contents = contents.encode("utf-8")
        if not isinstance(contents, (bytes, bytearray, memoryview)):
            raise TypeError("orjson.Fragment's argument must be bytes or str")
        self.contents = bytes(contents)


_ESC = _json.encoder.encode_basestring  # type: ignore[attr-defined]


def _str(s: str) -> str:
    try:
        s.encode("utf-8")
    except UnicodeEncodeError:
        raise JSONEncodeError("str is not valid UTF-8: surrogates not allowed") from None
    return _ESC(s)


def _float(f: float) -> str:
    if math.isnan(f) or math.isinf(f):
        return "null"
    r = repr(f)
    if "e-" in r:
        mant, exp = r.split("e-")
        e = int(exp)
        if e == 5:
            neg = mant.startswith("-")
            digits = mant.lstrip("-").replace(".", "")
            return ("-" if neg else "") + "0.0000" + digits
        r = f"{mant}e-{e}"
    return r


def _int(i: int, opt: int) -> str:
    if opt & OPT_STRICT_INTEGER:
        if not -_I53 <= i <= _I53:
            raise JSONEncodeError("Integer exceeds 53-bit range")
    elif not _I64_MIN <= i <= _U64_MAX:
        raise JSONEncodeError("Integer exceeds 64-bit range")
    return int.__repr__(i)


def _dt_str(o, opt: int) -> str:
    if isinstance(o, _dt.datetime):
        off = o.utcoffset()
        if opt & OPT_OMIT_MICROSECONDS:
            o = o.replace(microsecond=0)
        base = o.replace(tzinfo=None).isoformat()
        if off is None:
            if opt & OPT_NAIVE_UTC:
                return base + ("Z" if opt & OPT_UTC_Z else "+00:00")
            return base
        if off == _dt.timedelta(0) and opt & OPT_UTC_Z:
            return base + "Z"
        total = int(off.total_seconds())
        sign = "-" if total < 0 else "+"
        # orjson writes whole minutes, rounding a seconds part of 30 or more up (+01:00:30 -> +01:01).
        minutes = (abs(total) + 30) // 60
        hh, mm = divmod(minutes, 60)
        return base + f"{sign}{hh:02d}:{mm:02d}"
    if isinstance(o, _dt.time):
        if o.tzinfo is not None:
            raise JSONEncodeError("datetime.time must not have tzinfo set")
        if opt & OPT_OMIT_MICROSECONDS:
            o = o.replace(microsecond=0)
        return o.isoformat()
    return o.isoformat()


def _is_numpy(o) -> bool:
    return type(o).__module__ == "numpy" and "numpy" in sys.modules


_NO = object()
_NP_UNSUPPORTED = object()


def _f32(x) -> "Fragment":
    """Format a float16/float32 value as orjson does: shortest float32 digits, positional
    for 1e-6 <= |x| < 1e13, otherwise d.ddde+N / d.ddde-N."""
    np = sys.modules["numpy"]
    v = np.float32(x)
    if not np.isfinite(v):
        return Fragment(b"null")
    if v == 0:
        return Fragment(b"-0.0" if np.signbit(v) else b"0.0")
    sci = np.format_float_scientific(v, unique=True, trim="-")
    mant, exp = sci.split("e")
    e = int(exp)
    if -6 <= e < 13:
        pos = np.format_float_positional(v, unique=True, trim="-")
        if "." not in pos:
            pos += ".0"
        return Fragment(pos)
    return Fragment(f"{mant}e{'+' if e > 0 else '-'}{abs(e)}")


def _np_datetime(x) -> _dt.datetime:
    np = sys.modules["numpy"]
    v = x.astype("datetime64[us]").item()
    if not isinstance(v, _dt.datetime):
        if isinstance(v, _dt.date):
            return _dt.datetime(v.year, v.month, v.day)
        raise JSONEncodeError(f"unrepresentable numpy.datetime64: {x!r}")
    return v


def _np_value(o):
    """Convert a numpy scalar or array to plain Python values as orjson does, or return _NO."""
    np = sys.modules["numpy"]
    if isinstance(o, np.ndarray):
        # orjson only takes C-contiguous arrays with at least one dimension; others go to default.
        if o.ndim == 0 or not o.flags["C_CONTIGUOUS"]:
            return _NO
        kind, size = o.dtype.kind, o.dtype.itemsize
        if kind in "biu" or (kind == "f" and size == 8):
            return o.tolist()
        if kind == "f" and size in (2, 4):
            conv = _f32
        elif kind == "M":
            conv = _np_datetime
        else:
            return _NP_UNSUPPORTED

        def walk(a):
            if a.ndim == 1:
                return [conv(x) for x in a]
            return [walk(x) for x in a]

        return walk(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        size = o.dtype.itemsize
        if size == 8:
            return float(o)
        if size in (2, 4):
            return _f32(o)
        return _NO
    if isinstance(o, np.datetime64):
        return _np_datetime(o)
    return _NO


class _Enc:
    def __init__(self, default: Optional[Callable[[Any], Any]], opt: int):
        self.default = default
        self.opt = opt
        self.indent = bool(opt & OPT_INDENT_2)

    def key(self, k) -> str:
        if type(k) is str:
            return k
        if isinstance(k, str):
            # orjson accepts str subclasses as keys only with OPT_NON_STR_KEYS.
            if not self.opt & OPT_NON_STR_KEYS:
                raise JSONEncodeError("Dict key must be str")
            return str.__str__(k)
        if not self.opt & OPT_NON_STR_KEYS:
            raise JSONEncodeError("Dict key must be str")
        if k is None:
            return "null"
        if isinstance(k, bool):
            return "true" if k else "false"
        if isinstance(k, int):
            return _int(int(k), self.opt)
        if isinstance(k, float):
            return _float(k)
        if isinstance(k, enum.Enum):
            return self.key(k.value)
        if isinstance(k, (_dt.datetime, _dt.date, _dt.time)):
            return _dt_str(k, self.opt)
        if isinstance(k, uuid.UUID):
            return str(k)
        raise JSONEncodeError("Dict key must a type serializable with OPT_NON_STR_KEYS")

    def enc(self, o, depth: int, level: int) -> str:
        if depth > _MAX_DEPTH:
            raise JSONEncodeError("Recursion limit reached")
        opt = self.opt
        t = type(o)
        if t is str:
            return _str(o)
        if o is None:
            return "null"
        if t is bool:
            return "true" if o else "false"
        if t is int:
            return _int(o, opt)
        if t is float:
            return _float(o)
        if t is dict:
            return self.obj(o, depth, level)
        if t is list or t is tuple:
            return self.arr(o, depth, level)
        if isinstance(o, Fragment):
            return o.contents.decode("utf-8")
        if isinstance(o, (_dt.datetime, _dt.date, _dt.time)) and not opt & OPT_PASSTHROUGH_DATETIME:
            return '"' + _dt_str(o, opt) + '"'
        if isinstance(o, enum.Enum):
            return self.enc(o.value, depth + 1, level)
        if isinstance(o, uuid.UUID):
            return '"' + str(o) + '"'
        if not opt & OPT_PASSTHROUGH_SUBCLASS:
            if isinstance(o, str):
                return _str(str.__str__(o))
            if isinstance(o, bool):
                return "true" if o else "false"
            if isinstance(o, int):
                return _int(int(o), opt)
            if isinstance(o, dict):
                return self.obj(o, depth, level)
            if isinstance(o, list):
                return self.arr(o, depth, level)
        # orjson does not serialize float subclasses (including numpy.float64 without
        # OPT_SERIALIZE_NUMPY); they go to default= or raise.
        if dataclasses.is_dataclass(o) and not isinstance(o, type) and not opt & OPT_PASSTHROUGH_DATACLASS:
            fields = {f.name: getattr(o, f.name) for f in dataclasses.fields(o) if not f.name.startswith("_")}
            return self.obj(fields, depth, level, sort=False)
        if opt & OPT_SERIALIZE_NUMPY and _is_numpy(o):
            v = _np_value(o)
            if v is _NP_UNSUPPORTED:
                if self.default is None:
                    raise JSONEncodeError("unsupported datatype in numpy array")
            elif v is not _NO:
                return self.enc(v, depth, level)
        if self.default is not None:
            try:
                new = self.default(o)
            except Exception as e:
                raise JSONEncodeError(f"Type is not JSON serializable: {t.__name__}") from e
            return self.enc(new, depth + 1, level)
        raise JSONEncodeError(f"Type is not JSON serializable: {t.__name__}")

    # obj() and arr() use plain loops, not generator expressions: each generator adds a Python
    # frame per nesting level, and on Python 3.9-3.11 orjson's 254 levels then hit RecursionError.
    def obj(self, d, depth: int, level: int, sort: bool = True) -> str:
        if depth >= _MAX_DEPTH:
            raise JSONEncodeError("Recursion limit reached")
        if not d:
            return "{}"
        items = [(self.key(k), v) for k, v in d.items()]
        if sort and self.opt & OPT_SORT_KEYS:
            items.sort(key=lambda kv: kv[0])
        # Like orjson, OPT_NON_STR_KEYS can produce duplicate keys ({1: "a", "1": "b"}); they are kept.
        enc = self.enc
        parts = []
        if self.indent:
            pad = "  " * (level + 1)
            for k, v in items:
                parts.append(pad + _ESC(k) + ": " + enc(v, depth + 1, level + 1))
            return "{\n" + ",\n".join(parts) + "\n" + "  " * level + "}"
        for k, v in items:
            parts.append(_ESC(k) + ":" + enc(v, depth + 1, level))
        return "{" + ",".join(parts) + "}"

    def arr(self, a, depth: int, level: int) -> str:
        if depth >= _MAX_DEPTH:
            raise JSONEncodeError("Recursion limit reached")
        if not a:
            return "[]"
        enc = self.enc
        parts = []
        if self.indent:
            pad = "  " * (level + 1)
            for v in a:
                parts.append(pad + enc(v, depth + 1, level + 1))
            return "[\n" + ",\n".join(parts) + "\n" + "  " * level + "]"
        for v in a:
            parts.append(enc(v, depth + 1, level))
        return "[" + ",".join(parts) + "]"


def dumps(__obj: Any, default: Optional[Callable[[Any], Any]] = None, option: Optional[int] = None) -> bytes:
    """Serialize to JSON bytes, as orjson.dumps does."""
    opt = 0 if option is None else option
    if not isinstance(opt, int) or isinstance(opt, bool) or opt < 0 or opt > _ALL_OPTS:
        raise JSONEncodeError("Invalid opts")
    if default is not None and not callable(default):
        raise JSONEncodeError("default must be a callable")
    try:
        out = _Enc(default, opt).enc(__obj, 0, 0)
    except RecursionError:
        # Only reachable when the caller is already deep in its own stack.
        raise JSONEncodeError("Recursion limit reached") from None
    if opt & OPT_APPEND_NEWLINE:
        out += "\n"
    return out.encode("utf-8")


_MAX_DECODE_DEPTH = 1024


def _depth_exceeds(o, limit: int) -> bool:
    """Breadth-first nesting depth of a decoded document (containers only)."""
    level = [o]
    depth = 0
    while level:
        depth += 1
        if depth > limit:
            return True
        nxt = []
        for x in level:
            items = x.values() if type(x) is dict else x
            nxt.extend([v for v in items if type(v) is dict or type(v) is list])
        level = nxt
    return False


def _bad_constant(name: str):
    raise ValueError(f"{name} is not valid JSON")


def _parse_int(s: str):
    if len(s) < 19:
        return int(s)
    i = int(s)
    if _I64_MIN <= i <= _U64_MAX:
        return i
    return _parse_float(s)


def _parse_float(s: str) -> float:
    f = float(s)
    if math.isinf(f):
        raise ValueError("number out of range")
    return f


def loads(__obj) -> Any:
    """Deserialize JSON from bytes, bytearray, memoryview or str, as orjson.loads does."""
    if isinstance(__obj, (bytes, bytearray, memoryview)):
        raw = bytes(__obj)
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise JSONDecodeError(f"str is not valid UTF-8: {e.reason}", raw.decode("utf-8", "replace"), e.start) from None
    elif isinstance(__obj, str):
        s = __obj
        try:
            s.encode("utf-8")
        except UnicodeEncodeError as e:
            raise JSONDecodeError("str is not valid UTF-8: surrogates not allowed", "", e.start) from None
    else:
        raise JSONDecodeError(f"Input must be bytes, bytearray, memoryview, or str", "", 0)
    if s.startswith("\ufeff"):
        raise JSONDecodeError("Input must not start with a byte order mark", s, 0)
    try:
        result = _json.loads(s, parse_constant=_bad_constant, parse_int=_parse_int, parse_float=_parse_float)
    except _json.JSONDecodeError as e:
        raise JSONDecodeError(e.msg, e.doc, e.pos) from None
    except ValueError as e:
        raise JSONDecodeError(str(e), s, 0) from None
    except RecursionError:
        raise JSONDecodeError("Recursion limit reached", s, 0) from None
    # orjson rejects nesting deeper than 1024. The json module stops near 1000 on Python 3.9-3.11
    # (RecursionError above) but accepts far deeper documents on 3.12+, so check after parsing.
    if (type(result) is dict or type(result) is list) and s.count("[") + s.count("{") > _MAX_DECODE_DEPTH \
            and _depth_exceeds(result, _MAX_DECODE_DEPTH):
        raise JSONDecodeError("depth limit exceeded", s, 0)
    # The json module accepts unpaired surrogate escapes ("\ud800"); orjson rejects them.
    if _SURROGATE_ESC.search(s) and _has_surrogate(result):
        raise JSONDecodeError("unexpected end of hex escape: lone surrogate", s, 0)
    return result


_SURROGATE_ESC = re.compile(r"\\u[dD][89a-fA-F]")


def _has_surrogate(o) -> bool:
    stack = [o]
    while stack:
        x = stack.pop()
        if type(x) is str:
            try:
                x.encode("utf-8")
            except UnicodeEncodeError:
                return True
        elif type(x) is dict:
            stack.extend(x.keys())
            stack.extend(x.values())
        elif type(x) is list:
            stack.extend(x)
    return False


def install(force: bool = False) -> bool:
    """Make later `import orjson` statements (yours and your dependencies') get this module.

    Returns True if installed. Does nothing if orjson is already in sys.modules, unless force=True.
    """
    me = sys.modules[__name__]
    current = sys.modules.get("orjson")
    if current is me:
        return True
    if current is not None and not force:
        # The native orjson is already in sys.modules; modules holding it keep it either way.
        return False
    sys.modules["orjson"] = me
    return True
