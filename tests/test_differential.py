"""Byte-for-byte comparison with the real orjson (installed only for tests)."""
import dataclasses
import datetime as dt
import enum
import random
import uuid

import pytest

import orjson_compat as oc

orjson = pytest.importorskip("orjson")

OPTS = [0, oc.OPT_INDENT_2, oc.OPT_SORT_KEYS, oc.OPT_INDENT_2 | oc.OPT_SORT_KEYS, oc.OPT_NAIVE_UTC, oc.OPT_UTC_Z,
        oc.OPT_NAIVE_UTC | oc.OPT_UTC_Z, oc.OPT_OMIT_MICROSECONDS, oc.OPT_APPEND_NEWLINE, oc.OPT_NON_STR_KEYS,
        oc.OPT_NON_STR_KEYS | oc.OPT_SORT_KEYS]


@dataclasses.dataclass
class Point:
    x: int
    y: float
    label: str = "p"


class Color(enum.Enum):
    RED = "red"
    ONE = 1


class MyStr(str):
    pass


def rand_scalar(r):
    k = r.randrange(14)
    if k == 0:
        return None
    if k == 1:
        return r.random() < 0.5
    if k == 2:
        return r.randint(-(2 ** 63), 2 ** 64 - 1)
    if k == 3:
        return r.randint(-1000, 1000)
    if k == 4:
        return r.choice([0.0, -0.0, 1e16, 1e-5, 1.5e-7, 123.456, 1e300, 5e-324, float("nan"), float("inf")])
    if k == 5:
        return r.uniform(-1e6, 1e6) * 10 ** r.randint(-12, 22)
    if k == 6:
        return "".join(chr(r.choice([r.randint(0, 0x7f), r.randint(0x80, 0xd7ff), r.randint(0xe000, 0x10ffff)])) for _ in range(r.randint(0, 12)))
    if k == 7:
        return dt.datetime(r.randint(1, 9999), r.randint(1, 12), r.randint(1, 28), r.randint(0, 23), r.randint(0, 59), r.randint(0, 59), r.choice([0, r.randint(0, 999999)]),
                           tzinfo=r.choice([None, dt.timezone.utc, dt.timezone(dt.timedelta(hours=5, minutes=30)), dt.timezone(dt.timedelta(hours=-8))]))
    if k == 8:
        return dt.date(r.randint(1, 9999), r.randint(1, 12), r.randint(1, 28))
    if k == 9:
        # orjson 3.13.0 drops leading zeros of microseconds below 100000 in datetime.time
        # (time(1, 2, 3, 95978) -> "01:02:03.95978"); orjson-compat writes ".095978". See test_time_microseconds.
        return dt.time(r.randint(0, 23), r.randint(0, 59), r.randint(0, 59), r.choice([0, r.randint(100000, 999999)]))
    if k == 10:
        return uuid.UUID(int=r.getrandbits(128))
    if k == 11:
        return r.choice(list(Color))
    if k == 12:
        return Point(r.randint(0, 9), r.random(), "q")
    return MyStr("sub")


def rand_obj(r, depth=0):
    if depth > 4 or r.random() < 0.4:
        return rand_scalar(r)
    if r.random() < 0.5:
        return [rand_obj(r, depth + 1) for _ in range(r.randint(0, 5))]
    return {"k" + str(r.randint(0, 50)): rand_obj(r, depth + 1) for _ in range(r.randint(0, 5))}


def rand_key_obj(r):
    keys = [r.randint(-5, 5), 1.5, True, None, "s", dt.date(2026, 1, 1), uuid.UUID(int=1), Color.RED]
    return {r.choice(keys): r.randint(0, 9) for _ in range(r.randint(0, 6))}


@pytest.mark.parametrize("seed", range(40))
def test_dumps_matches_orjson(seed):
    r = random.Random(seed)
    for _ in range(100):
        obj = rand_obj(r)
        opt = r.choice(OPTS)
        try:
            want = orjson.dumps(obj, option=opt)
        except orjson.JSONEncodeError:
            with pytest.raises(oc.JSONEncodeError):
                oc.dumps(obj, option=opt)
            continue
        assert oc.dumps(obj, option=opt) == want, (obj, opt)


@pytest.mark.parametrize("seed", range(10))
def test_non_str_keys_match(seed):
    r = random.Random(1000 + seed)
    for _ in range(100):
        obj = rand_key_obj(r)
        for opt in (oc.OPT_NON_STR_KEYS, oc.OPT_NON_STR_KEYS | oc.OPT_SORT_KEYS):
            assert oc.dumps(obj, option=opt) == orjson.dumps(obj, option=opt), obj


@pytest.mark.parametrize("seed", range(20))
def test_loads_roundtrip_matches_orjson(seed):
    r = random.Random(2000 + seed)
    for _ in range(100):
        obj = rand_obj(r)
        data = orjson.dumps(obj, option=oc.OPT_NON_STR_KEYS)
        a, b = orjson.loads(data), oc.loads(data)
        assert a == b or (a != a and b != b)
        assert oc.loads(data.decode("utf-8")) == a or a != a


BAD_INPUTS = [b"", b"NaN", b"[Infinity]", b"-Infinity", b"\xff", b"{", b"[1,]", b'{"a":1,}', b"\xef\xbb\xbf[]",
              b"1e400", b"[1] x", b"'a'", b"[" * 2000 + b"]" * 2000]


@pytest.mark.parametrize("data", BAD_INPUTS, ids=range(len(BAD_INPUTS)))
def test_loads_rejects_what_orjson_rejects(data):
    with pytest.raises(orjson.JSONDecodeError):
        orjson.loads(data)
    with pytest.raises(oc.JSONDecodeError):
        oc.loads(data)


GOOD_INPUTS = [b"123456789012345678901234567890", b"-0", b"-0.0", b"18446744073709551615", b"-9223372036854775808",
               b'{"a":1,"a":2}', b'"\\ud83d\\ude00"', b"  [1, 2.5e3, true, null]  ", b'"\\u0000"']


@pytest.mark.parametrize("data", GOOD_INPUTS, ids=range(len(GOOD_INPUTS)))
def test_loads_edge_values(data):
    a, b = orjson.loads(data), oc.loads(data)
    assert a == b and type(a) is type(b)


def test_option_values_are_orjsons():
    for name in dir(orjson):
        if name.startswith("OPT_"):
            assert getattr(oc, name) == getattr(orjson, name), name


def test_errors_and_types():
    for bad in ({1: 2}, 2 ** 64, object(), dt.time(1, tzinfo=dt.timezone.utc)):
        with pytest.raises(orjson.JSONEncodeError):
            orjson.dumps(bad)
        with pytest.raises(oc.JSONEncodeError):
            oc.dumps(bad)
    assert issubclass(oc.JSONEncodeError, TypeError)
    assert issubclass(oc.JSONDecodeError, ValueError)
    assert oc.dumps(2 ** 53, option=oc.OPT_STRICT_INTEGER) != b"" if False else True
    with pytest.raises(oc.JSONEncodeError):
        oc.dumps(2 ** 53, option=oc.OPT_STRICT_INTEGER)
    with pytest.raises(orjson.JSONEncodeError):
        orjson.dumps(2 ** 53, option=orjson.OPT_STRICT_INTEGER)


def test_default_and_fragment():
    class Thing:
        pass

    d = lambda o: {"thing": True}
    assert oc.dumps([Thing()], default=d) == orjson.dumps([Thing()], default=d)
    assert oc.dumps({"raw": oc.Fragment(b'{"x":1}')}) == orjson.dumps({"raw": orjson.Fragment(b'{"x":1}')})
    assert oc.dumps(MyStr("x"), default=str, option=oc.OPT_PASSTHROUGH_SUBCLASS) == orjson.dumps(MyStr("x"), default=str, option=orjson.OPT_PASSTHROUGH_SUBCLASS)
    p = Point(1, 2.0)
    assert oc.dumps(p, default=lambda o: "dc", option=oc.OPT_PASSTHROUGH_DATACLASS) == b'"dc"'


def test_trail_of_bits_cache_poisoning_payload_is_decoded_correctly():
    # From the Trail of Bits post (10 Dec 2026): orjson <= 3.13.0 returns {'admin': True} for the second call.
    oc.loads(b'{"admin":false}')
    assert oc.loads(b'{"group:tkim2bobgfja6gmln7n":true}') == {"group:tkim2bobgfja6gmln7n": True}


def test_time_microseconds_are_zero_padded_unlike_orjson():
    t = dt.time(18, 7, 25, 95978)
    assert oc.dumps(t) == b'"18:07:25.095978"'
    assert t.isoformat() == "18:07:25.095978"


# ---- NumPy (added 15 Dec 2026 review) ---------------------------------------------------

np = pytest.importorskip("numpy")
NP = oc.OPT_SERIALIZE_NUMPY


def _same(obj, opt=0, default=None):
    def run(m):
        try:
            return m.dumps(obj, option=opt, default=default)
        except TypeError as e:
            return type(e)
    a, b = run(orjson), run(oc)
    assert a == b or (a is orjson.JSONEncodeError and b is oc.JSONEncodeError), (a[:200], b[:200])


def test_numpy_float32_float16_sweep():
    for k in range(-46, 39):
        for m in (1.0, 1.2345678, 9.999, -3.3):
            with np.errstate(all="ignore"):
                v = np.float32(m * 10.0 ** k)
                h = np.float16(v)
            _same(np.array([v]), NP)
            _same(v, NP)
            _same(h, NP)


def test_numpy_random_arrays():
    r = random.Random(7)
    _same(np.array([r.uniform(-1, 1) * 10 ** r.randint(-40, 38) for _ in range(5000)], dtype=np.float32), NP)
    _same(np.array([r.uniform(-1, 1) * 10 ** r.randint(-5, 4) for _ in range(2000)], dtype=np.float16), NP)
    _same(np.array([r.uniform(-1, 1) * 10 ** r.randint(-300, 300) for _ in range(5000)]), NP)
    _same(np.arange(-60, 60, dtype=np.int64).reshape(2, 3, 20), NP | oc.OPT_INDENT_2)
    for dtype in (np.int8, np.int16, np.int32, np.uint8, np.uint16, np.uint32, np.uint64, np.bool_):
        _same(np.array([[0, 1], [1, 0]], dtype=dtype), NP)


def test_numpy_datetime64_and_refusals():
    for unit in ("Y", "M", "D", "h", "m", "s", "ms", "us", "ns"):
        a = np.array(["2021-02-03"], dtype=f"datetime64[{unit}]")
        for opt in (NP, NP | oc.OPT_NAIVE_UTC, NP | oc.OPT_NAIVE_UTC | oc.OPT_UTC_Z, NP | oc.OPT_OMIT_MICROSECONDS):
            _same(a, opt)
    _same(np.array(["2021-01-01T01:02:03.123456789"], dtype="datetime64[ns]"), NP)
    for bad in (np.arange(6).reshape(2, 3)[:, ::2], np.array(5), np.array([1, "a"], dtype=object), np.array(["a"])):
        _same(bad, NP, default=lambda o: "D")
        _same(bad, NP)
    _same(np.float64(1.5))
    _same(np.float32(0.1))
