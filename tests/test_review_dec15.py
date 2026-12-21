"""Regression tests for the 15 Dec 2026 review. Expected bytes were taken from orjson 3.13.0
and are hard-coded, so these run without orjson installed."""
import datetime as dt
import json
import os
import stat
import sys

import pytest

import orjson_compat as oc
from orjson_compat import audit


# ---- dumps ------------------------------------------------------------------------------

class MyFloat(float):
    pass


class MyStr(str):
    pass


def test_float_subclass_is_not_serialized_like_orjson():
    with pytest.raises(oc.JSONEncodeError):
        oc.dumps(MyFloat(1.5))
    assert oc.dumps(MyFloat(1.5), default=float) == b"1.5"


def test_str_subclass_key_needs_non_str_keys():
    with pytest.raises(oc.JSONEncodeError):
        oc.dumps({MyStr("k"): 1})
    assert oc.dumps({MyStr("k"): 1}, option=oc.OPT_NON_STR_KEYS) == b'{"k":1}'


def test_non_str_keys_keep_duplicates_like_orjson():
    assert oc.dumps({1: "a", "1": "b"}, option=oc.OPT_NON_STR_KEYS) == b'{"1":"a","1":"b"}'


def nest(n, make=lambda x: [x], leaf=None):
    x = [] if leaf is None else leaf
    for _ in range(n - 1):
        x = make(x)
    return x


def test_recursion_limit_matches_orjson_254():
    assert oc.dumps(nest(254)).startswith(b"[[")
    with pytest.raises(oc.JSONEncodeError):
        oc.dumps(nest(255))
    assert oc.dumps(nest(254, lambda x: {"a": x}, {})).startswith(b'{"a"')
    with pytest.raises(oc.JSONEncodeError):
        oc.dumps(nest(255, lambda x: {"a": x}, {}))


@pytest.mark.parametrize("seconds,expected", [(29, "+01:00"), (30, "+01:01"), (90, "+01:02"), (-30, "-01:01"), (-29, "-01:00"), (-90, "-01:02")])
def test_sub_minute_utc_offsets_round_like_orjson(seconds, expected):
    tz = dt.timezone(dt.timedelta(hours=1 if seconds > 0 else -1) + dt.timedelta(seconds=seconds))
    out = oc.dumps(dt.datetime(2020, 1, 1, tzinfo=tz))
    assert out == ('"2020-01-01T00:00:00' + expected + '"').encode()


# ---- numpy ------------------------------------------------------------------------------

try:
    import numpy as np  # noqa: F811
except ImportError:  # pragma: no cover
    np = None
needs_numpy = pytest.mark.skipif(np is None, reason="numpy not installed")
N = oc.OPT_SERIALIZE_NUMPY


@needs_numpy
def test_numpy_scalars_need_the_option():
    with pytest.raises(oc.JSONEncodeError):
        oc.dumps(np.float64(1.5))
    with pytest.raises(oc.JSONEncodeError):
        oc.dumps(np.float32(0.1))
    assert oc.dumps(np.float64(1.5), option=N) == b"1.5"


@needs_numpy
def test_float32_uses_float32_shortest_digits_and_orjson_layout():
    arr = np.array([0.1, 1e-6, 1.2345678e-6, 1e-7, 1e13, 1.2345678e13, 16777216.0, 3.4028235e38, 1.5e-5, -0.0], dtype=np.float32)
    assert oc.dumps(arr, option=N) == b"[0.1,0.000001,0.0000012345678,1e-7,1e+13,1.2345678e+13,16777216.0,3.4028235e+38,0.000015,-0.0]"
    assert oc.dumps(np.float32(0.1), option=N) == b"0.1"
    assert oc.dumps(np.array([np.nan, np.inf], dtype=np.float32), option=N) == b"[null,null]"


@needs_numpy
def test_float16_like_orjson():
    assert oc.dumps(np.array([np.float16(0.1)]), option=N) == b"[0.099975586]"
    assert oc.dumps(np.float16(65504), option=N) == b"65504.0"


@needs_numpy
def test_arrays_orjson_refuses_go_to_default():
    bad = [np.arange(6).reshape(2, 3)[:, ::2], np.array(5), np.array([1, "a"], dtype=object), np.array(["a"])]
    for a in bad:
        assert oc.dumps(a, option=N, default=lambda o: "D") == b'"D"'
        with pytest.raises(oc.JSONEncodeError):
            oc.dumps(a, option=N)


@needs_numpy
def test_datetime64_arrays_like_orjson():
    assert oc.dumps(np.array(["2021-02-03"], dtype="datetime64[D]"), option=N) == b'["2021-02-03T00:00:00"]'
    ns = np.array(["2021-01-01T01:02:03.123456789"], dtype="datetime64[ns]")
    assert oc.dumps(ns, option=N) == b'["2021-01-01T01:02:03.123456"]'
    assert oc.dumps(ns, option=N | oc.OPT_NAIVE_UTC | oc.OPT_UTC_Z) == b'["2021-01-01T01:02:03.123456Z"]'
    assert oc.dumps(ns, option=N | oc.OPT_OMIT_MICROSECONDS) == b'["2021-01-01T01:02:03"]'
    with pytest.raises(oc.JSONEncodeError):
        oc.dumps(np.array(["NaT"], dtype="datetime64[s]"), option=N)


@needs_numpy
def test_int_and_bool_arrays():
    assert oc.dumps(np.array([[1, 2], [3, 4]], dtype=np.uint8), option=N) == b"[[1,2],[3,4]]"
    assert oc.dumps(np.zeros((2, 0)), option=N) == b"[[],[]]"
    assert oc.dumps(np.array([True, False]), option=N) == b"[true,false]"


# ---- loads ------------------------------------------------------------------------------

def test_lone_surrogate_escape_is_rejected():
    with pytest.raises(oc.JSONDecodeError):
        oc.loads(b'"\\ud800"')
    with pytest.raises(oc.JSONDecodeError):
        oc.loads(b'{"\\udc00":1}')
    assert oc.loads(b'"\\ud83d\\ude00"') == "\U0001F600"
    assert oc.loads(b'"\\\\ud800"') == "\\ud800"


def test_depth_limit_1024():
    with pytest.raises(oc.JSONDecodeError):
        oc.loads("[" * 1025 + "]" * 1025)
    with pytest.raises(oc.JSONDecodeError):
        oc.loads('{"a":' * 1025 + "1" + "}" * 1025)
    wide = "[" + ",".join(["[1]"] * 5000) + "]"
    assert len(oc.loads(wide)) == 5000


@pytest.mark.skipif(sys.version_info < (3, 12), reason="the json module itself stops near depth 1000 before 3.12")
def test_depth_1024_accepted_on_312_plus():
    assert oc.loads("[" * 1024 + "]" * 1024)


def test_big_integers_become_floats_like_orjson():
    assert oc.loads("18446744073709551615") == 2 ** 64 - 1
    assert oc.loads("-9223372036854775808") == -(2 ** 63)
    assert isinstance(oc.loads("18446744073709551616"), float)
    assert isinstance(oc.loads("-9223372036854775809"), float)
    with pytest.raises(oc.JSONDecodeError):
        oc.loads("1e400")


# ---- install() --------------------------------------------------------------------------

@pytest.fixture
def clean_orjson_slot():
    saved = sys.modules.pop("orjson", None)
    yield
    sys.modules.pop("orjson", None)
    if saved is not None:
        sys.modules["orjson"] = saved


def test_install_is_idempotent_and_respects_an_imported_orjson(clean_orjson_slot):
    assert oc.install() is True
    assert oc.install() is True
    import orjson  # noqa: F401
    assert sys.modules["orjson"] is oc
    other = type(sys)("orjson")
    sys.modules["orjson"] = other
    assert oc.install() is False
    assert sys.modules["orjson"] is other
    assert oc.install(force=True) is True
    assert sys.modules["orjson"] is oc


# ---- audit --fix safety -----------------------------------------------------------------

def test_fix_does_not_follow_symlinks(tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("import orjson\n")
    proj = tmp_path / "proj"
    proj.mkdir()
    try:
        (proj / "link.py").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks not supported")
    rc = audit.main(["audit", str(proj), "--fix"])
    assert outside.read_text() == "import orjson\n"
    assert rc == 1


def test_fix_keeps_crlf_and_mode_and_skips_non_utf8(tmp_path):
    crlf = tmp_path / "a.py"
    crlf.write_bytes(b"import orjson\r\nx = orjson.dumps(1)\r\n")
    os.chmod(crlf, 0o751)
    latin = tmp_path / "b.py"
    latin.write_bytes(b"# caf\xe9\nimport orjson\n")
    rc = audit.main(["audit", str(tmp_path), "--fix"])
    assert crlf.read_bytes() == b"import orjson_compat as orjson\r\nx = orjson.dumps(1)\r\n"
    assert stat.S_IMODE(os.stat(crlf).st_mode) == 0o751
    assert latin.read_bytes() == b"# caf\xe9\nimport orjson\n"
    assert rc == 1  # b.py still imports orjson
    assert not [p for p in os.listdir(tmp_path) if p.startswith(".orjson-compat-")]


def test_fix_json_reports_skipped(tmp_path, capsys):
    (tmp_path / "b.py").write_bytes(b"# \xff\nimport orjson\n")
    audit.main(["audit", str(tmp_path), "--fix", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert out["fixed"] == [] and out["skipped"][0]["reason"] == "not valid UTF-8"


def test_audit_passes_after_fix_ci_gate(tmp_path):
    # Regression: the draft kept reporting "import orjson_compat as orjson", so the CI gate never went green.
    (tmp_path / "a.py").write_text("import orjson\nimport json, orjson as oj\nfrom orjson import dumps\n")
    assert audit.main(["audit", str(tmp_path)]) == 1
    assert audit.main(["audit", str(tmp_path), "--fix"]) == 1  # "import json, orjson as oj" is reported, not rewritten
    (tmp_path / "a.py").write_text("import orjson\nfrom orjson import dumps\n")
    assert audit.main(["audit", str(tmp_path), "--fix"]) == 0
    assert audit.main(["audit", str(tmp_path)]) == 0
    assert (tmp_path / "a.py").read_text() == "import orjson_compat as orjson\nfrom orjson_compat import dumps\n"


@pytest.mark.parametrize("line,hit", [
    ("import orjson", True), ("import orjson.foo", True), ("import json, orjson", True), ("import orjson as j", True),
    ("import orjson_compat as orjson", False), ("import orjsonx", False), ("from orjson import dumps", True),
    ("import json  # orjson later", False), ("from orjson_compat import dumps", False),
])
def test_import_detection(tmp_path, line, hit):
    (tmp_path / "a.py").write_text(line + "\n")
    assert bool(audit.scan([str(tmp_path)])["code"]) is hit
