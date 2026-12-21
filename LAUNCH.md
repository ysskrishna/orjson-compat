# Launch drafts (not posted)

## Show HN
Title: Show HN: orjson-compat – the orjson API in pure Python, for getting off orjson after the ToB disclosure
Body: Trail of Bits and OpenAI disclosed unpatched RCE and key-cache poisoning in orjson on 10 Dec, and recommend moving to stdlib json or jiter (or the meteorjson fork until May 2027). The catch is that orjson's API is different: bytes output, OPT_ flags, native datetime/UUID/dataclass/enum. orjson-compat reimplements that API on top of stdlib json, byte-identical to orjson 3.13.0 in 4,000 randomized tests, so the migration is one import. It also ships `orjson-compat audit --fix` to find imports, OPT_ flags and lockfile entries, and install() for dependencies that import orjson. Tradeoff: speed. dumps is about 4x slower than json.dumps and about 25x slower than orjson on my box, loads about 2x slower than json.loads, so if you need orjson's speed, meteorjson is the better stopgap. While testing I found orjson 3.13.0 drops the leading zero of time() microseconds (time(18,7,25,95978) -> "18:07:25.95978"). https://github.com/ysskrishna/orjson-compat

## X (@sivasaissk)
orjson has unpatched RCE + JWT-forging cache bugs (Trail of Bits, 10 Dec). Moving to stdlib json means rewriting every call (bytes, OPT_ flags, datetimes).

I built orjson-compat: same API, pure Python, byte-identical to orjson 3.13.0 in 4k random tests plus NumPy sweeps. One import change. Slower than orjson, so not for hot paths.
pip install orjson-compat
https://github.com/ysskrishna/orjson-compat

## Reddit r/Python (Showcase thread comment)
What it does: the orjson 3.x API (dumps/loads, OPT_ flags, Fragment, errors) on stdlib json, plus an audit/--fix CLI and an import shim. Target audience: teams told to leave orjson after the 10 Dec Trail of Bits disclosure who don't want to rewrite call sites or stay on a fork with a May 2027 end date. Comparison: meteorjson is a patched native fork; stdlib json/jiter need code changes; this keeps the API with no native code; it is slower than both orjson and json.dumps (numbers in the README).

## Portfolio bridge
Add a card on ysskrishna.space/projects linking the repo, and a short post "What changes when you leave orjson" built from the README's "What matches" and "Known differences" sections.
