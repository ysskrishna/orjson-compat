"""orjson-compat audit: find orjson in a project (code, requirements, lockfiles) and optionally rewrite imports.

    python -m orjson_compat audit [PATH ...] [--fix] [--json]

Exit code 1 when orjson is found (handy as a CI gate), 0 when the project is clean.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import tempfile
from typing import Dict, List, Optional

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".tox", ".nox", "build", "dist", ".mypy_cache", ".pytest_cache", "site-packages"}
IMPORT_RE = re.compile(r"^(\s*)import\s+orjson(\s*(?:#.*)?)$", re.M)
IMPORT_AS_RE = re.compile(r"^(\s*)import\s+orjson\s+as\s+(\w+)(\s*(?:#.*)?)$", re.M)
FROM_RE = re.compile(r"^(\s*)from\s+orjson\s+import\b", re.M)
# Candidate lines; _imports_orjson() then checks the module names (not the "as" alias,
# so "import orjson_compat as orjson" is not reported again after --fix).
ANY_IMPORT_RE = re.compile(r"^\s*(?:import\s+[^\n]*\borjson\b[^\n]*|from\s+orjson(?:\.\w+)?\s+import\b[^\n]*)", re.M)


def _imports_orjson(line: str) -> bool:
    s = line.split("#", 1)[0].strip()
    if s.startswith("from"):
        return True
    names = s[len("import"):].split(",")
    for part in names:
        mod = part.strip().split()[0] if part.strip() else ""
        if mod == "orjson" or mod.startswith("orjson."):
            return True
    return False
OPT_RE = re.compile(r"\bOPT_[A-Z0-9_]+\b")
REQ_RE = re.compile(r"^\s*orjson\b(?![\w-])", re.M | re.I)
LOCK_PATTERNS = {
    "uv.lock": re.compile(r'^name = "orjson"', re.M),
    "poetry.lock": re.compile(r'^name = "orjson"', re.M),
    "pdm.lock": re.compile(r'^name = "orjson"', re.M),
    "Pipfile.lock": re.compile(r'"orjson"\s*:'),
    "pylock.toml": re.compile(r'^name = "orjson"', re.M),
}
DEP_FILES = ("pyproject.toml", "setup.cfg", "setup.py", "Pipfile")
# Options orjson_compat reproduces byte for byte (see README).
SUPPORTED = {"OPT_APPEND_NEWLINE", "OPT_INDENT_2", "OPT_NAIVE_UTC", "OPT_NON_STR_KEYS", "OPT_OMIT_MICROSECONDS",
             "OPT_PASSTHROUGH_DATACLASS", "OPT_PASSTHROUGH_DATETIME", "OPT_PASSTHROUGH_SUBCLASS",
             "OPT_SERIALIZE_DATACLASS", "OPT_SERIALIZE_NUMPY", "OPT_SERIALIZE_UUID", "OPT_SORT_KEYS",
             "OPT_STRICT_INTEGER", "OPT_UTC_Z"}


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def scan(paths: List[str]) -> Dict[str, list]:
    found: Dict[str, list] = {"code": [], "deps": [], "locks": [], "options": []}
    opts = set()
    for root in paths:
        walk = [(os.path.dirname(root) or ".", [], [os.path.basename(root)])] if os.path.isfile(root) else os.walk(root)
        for d, dirs, files in walk:
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.endswith(".egg-info")]
            for f in files:
                p = os.path.join(d, f)
                try:
                    if f.endswith(".py"):
                        text = _read(p)
                        for m in ANY_IMPORT_RE.finditer(text):
                            if not _imports_orjson(m.group(0)):
                                continue
                            line = text.count("\n", 0, m.start()) + 1
                            found["code"].append({"file": p, "line": line, "text": m.group(0).strip()})
                        if "orjson" in text:
                            opts.update(OPT_RE.findall(text))
                    elif f in LOCK_PATTERNS:
                        if LOCK_PATTERNS[f].search(_read(p)):
                            found["locks"].append({"file": p})
                    elif f in DEP_FILES or (f.startswith("requirements") and f.endswith((".txt", ".in"))):
                        text = _read(p)
                        hit = REQ_RE.search(text) if f.startswith("requirements") else re.search(r"[\"'\s]orjson\b(?![\w-])", text)
                        if hit:
                            found["deps"].append({"file": p, "line": text.count("\n", 0, hit.start()) + 1})
                except OSError:
                    continue
    found["options"] = [{"name": o, "supported": o in SUPPORTED} for o in sorted(opts)]
    return found


def _fix_file(path: str) -> Optional[str]:
    """Rewrite one file in place. Returns None on success or a reason it was skipped.

    Safety: never follows symlinks, refuses non-UTF-8 files instead of replacing bytes,
    keeps CRLF/LF line endings and the file mode, and writes atomically (temp file + rename).
    """
    if os.path.islink(path):
        return "symlink, not followed"
    if not os.path.isfile(path):
        return "not a regular file"
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except UnicodeDecodeError:
        return "not valid UTF-8"
    new = fix_text(text)
    if new == text:
        return "nothing to rewrite"
    mode = stat.S_IMODE(os.stat(path).st_mode)
    fd, tmp = tempfile.mkstemp(prefix=".orjson-compat-", suffix=".tmp", dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(new)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return None


def fix_text(text: str) -> str:
    text = IMPORT_AS_RE.sub(lambda m: f"{m.group(1)}import orjson_compat as {m.group(2)}{m.group(3)}", text)
    text = IMPORT_RE.sub(lambda m: f"{m.group(1)}import orjson_compat as orjson{m.group(2)}", text)
    text = FROM_RE.sub(lambda m: f"{m.group(1)}from orjson_compat import", text)
    return text


def main(argv: Optional[List[str]] = None) -> int:
    from . import __version__

    ap = argparse.ArgumentParser(prog="orjson-compat", description="Find orjson in a project and move it to orjson_compat.")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit", help="list orjson imports, options, dependency lines and lockfile entries")
    a.add_argument("--version", action="version", version=f"orjson-compat {__version__}")
    a.add_argument("paths", nargs="*", default=["."])
    a.add_argument("--fix", action="store_true", help="rewrite 'import orjson' and 'from orjson import' in .py files")
    a.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    res = scan(args.paths)
    fixed = []
    skipped = []
    if args.fix:
        for hit in sorted({h["file"] for h in res["code"]}):
            why = _fix_file(hit)
            if why is None:
                fixed.append(hit)
            elif why != "nothing to rewrite":
                skipped.append({"file": hit, "reason": why})
    if args.json:
        print(json.dumps({**res, "fixed": sorted(fixed), "skipped": skipped}, indent=2))
    else:
        for h in res["code"]:
            print(f"{h['file']}:{h['line']}: import: {h['text']}")
        for o in res["options"]:
            print(f"option {o['name']}: {'supported' if o['supported'] else 'NOT supported by orjson_compat'}")
        for h in res["deps"]:
            print(f"{h['file']}:{h['line']}: dependency on orjson")
        for h in res["locks"]:
            print(f"{h['file']}: lockfile resolves orjson (direct or transitive; see 'uv tree --invert --package orjson')")
        for f in sorted(fixed):
            print(f"fixed imports in {f}")
        for sk in skipped:
            print(f"not fixed {sk['file']}: {sk['reason']}")
        if fixed:
            print("--fix only rewrites imports: also replace orjson with orjson-compat in your dependency files")
        total = len(res["code"]) + len(res["deps"]) + len(res["locks"])
        print("orjson not found" if not total else f"{total} orjson reference(s) found")
    remaining = scan(args.paths) if fixed else res
    return 1 if (remaining["code"] or remaining["deps"] or remaining["locks"]) else 0
