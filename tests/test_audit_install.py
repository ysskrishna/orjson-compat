import json
import os
import subprocess
import sys
import textwrap

import orjson_compat
from orjson_compat.audit import fix_text, main, scan

SRC = os.path.join(os.path.dirname(__file__), "..", "src")


def make_project(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.py").write_text(textwrap.dedent('''\
        import orjson
        import orjson as oj  # fast json
        from orjson import dumps, OPT_INDENT_2
        print(orjson.dumps({}, option=orjson.OPT_SORT_KEYS))
        s = "import orjson inside a string is not touched on the same line"
    '''))
    (tmp_path / "requirements.txt").write_text("fastapi\norjson>=3.10\norjson-stubs\n")
    (tmp_path / "uv.lock").write_text('[[package]]\nname = "orjson"\nversion = "3.13.0"\n')
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "x.py").write_text("import orjson\n")
    return tmp_path


def test_scan_finds_imports_deps_locks_and_options(tmp_path):
    res = scan([str(make_project(tmp_path))])
    assert len(res["code"]) == 3
    assert [d["line"] for d in res["deps"]] == [2]
    assert len(res["locks"]) == 1
    assert {o["name"] for o in res["options"]} == {"OPT_INDENT_2", "OPT_SORT_KEYS"}


def test_fix_rewrites_imports_only():
    out = fix_text("import orjson\nimport orjson as oj  # c\nfrom orjson import dumps\nx = 'import orjson'\n")
    assert out == "import orjson_compat as orjson\nimport orjson_compat as oj  # c\nfrom orjson_compat import dumps\nx = 'import orjson'\n"


def test_cli_exit_codes(tmp_path, capsys):
    p = make_project(tmp_path)
    assert main(["audit", str(p), "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["locks"]
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "b.py").write_text("import json\n")
    assert main(["audit", str(clean)]) == 0


def test_fixed_code_runs(tmp_path):
    p = make_project(tmp_path)
    main(["audit", str(p / "app"), "--fix"])
    src = (p / "app" / "a.py").read_text()
    assert "import orjson\n" not in src
    env = dict(os.environ, PYTHONPATH=SRC)
    r = subprocess.run([sys.executable, str(p / "app" / "a.py")], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and r.stdout.strip() == "b'{}'"


def test_install_redirects_third_party_imports():
    code = "import orjson_compat; assert orjson_compat.install(); import orjson; print(orjson.__name__, orjson.dumps([1]))"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=SRC))
    assert r.stdout.strip() == "orjson_compat b'[1]'", r.stderr
