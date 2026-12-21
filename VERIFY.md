# VERIFY: orjson-compat 0.1.0

Reviewed and fixed 15 Dec 2026 (draft from 13 Dec). Nothing was pushed or published.

## Checks repeated on 15 Dec 2026
- Trail of Bits post exists (10 Dec 2026): https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/ . It names orjson 3.13.0 as affected, recommends stdlib json or jiter, and meteorjson until 31 May 2027.
- Python forum notice exists: https://discuss.python.org/t/critical-unpatched-vulnerabilities-in-orjson/110563
- PyPI orjson latest is still 3.13.0 (no patched release).
- Names free: PyPI `orjson-compat` (404), GitHub `ysskrishna/orjson-compat` (404). No pure-Python drop-in found on GitHub search (meteorjson and nbjson are native).

## Tests (my computer, `PYTHONPATH=src python -W error -m pytest`)
| Python | Result |
|---|---|
| 3.9 | 38 passed, 2 skipped (no orjson 3.13.0 build for 3.9, so no differential tests) |
| 3.10, 3.11 | 138 passed, 1 skipped (deep-nesting test needs 3.12+) |
| 3.12, 3.13, 3.14 | 139 passed |
Differential tests compare bytes with real orjson 3.13.0 and numpy 2.5.5 (installed for tests only).
- Wheel built with `uv build`, installed in clean venvs on 3.9 and 3.14 (no native orjson present): dumps/loads, install(), `orjson-compat audit` and `audit --fix` all work; the fixed file runs.

## Main fixes vs the draft
float subclasses and np.float64 refused as orjson does; float16/32 digits and layout; datetime64 arrays; arrays orjson refuses go to default; str-subclass keys; duplicate non-str keys kept; sub-minute UTC offsets; 254-level dump limit on 3.9-3.11; loads rejects lone surrogates and depth > 1024 on 3.12+; loads speed; audit gate now passes after --fix; --fix is symlink-safe, UTF-8 only, CRLF/mode preserving and atomic; README speed claim corrected (dumps about 4x slower than json, about 25x slower than orjson); CI on 3.9-3.14 with verified SHA pins; publish workflow guards tag-on-main and version match.

## Not verified
- GitHub workflows on real runners; real downstream libraries under install().
- Big-endian NumPy arrays; datetime64 outside datetime range; speed on other machines.
- On 3.9-3.11, documents nested 996-1024 deep are rejected (stdlib limit), documented in the README.
- Known intentional difference: datetime.time microseconds below 100000 (orjson drops the leading zero; we write ISO).

## Ship (about 15 min)
1. `tar xzf orjson-compat.tar.gz && cd orjson-compat` (one commit on main, author ysskrishna).
2. Create empty public repo `ysskrishna/orjson-compat`; `git remote add origin git@github.com:ysskrishna/orjson-compat.git && git push -u origin main`.
3. Settings > Environments: create `pypi` with yourself as required reviewer.
4. PyPI > Publishing > pending publisher: project `orjson-compat`, owner `ysskrishna`, repo `orjson-compat`, workflow `publish.yml`, environment `pypi`.
5. `git tag v0.1.0 && git push origin v0.1.0`, approve the deployment.
6. Check: `pipx run --spec orjson-compat orjson-compat audit .`
