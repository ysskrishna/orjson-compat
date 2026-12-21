## Why

<!-- What was wrong or missing, and who it affects. Link the issue: "Fixes #123". -->

## What changed

<!-- The changes a reviewer needs to know, in a few bullets. -->

## Screenshots (visible changes only)

<!--
Required when the PR changes anything a user can see: CLI help text, README
examples, or error messages shown to callers. Otherwise delete this section.

- Paste the command and its output, or the before and after message.
- No screenshots are needed for internal refactors.
-->

## How I verified

<!--
- `PYTHONPATH=src python -W error -m pytest -q` result, and the Python version.
- Whether the differential tests ran (they need orjson 3.13.0, Python 3.10+).
- What you checked by hand, if anything.
-->

## Merge Danger

**Door:** <!-- two-way: a revert fully undoes it (docs, messages, CLI flags that
nothing has stored). one-way: a revert can't fully undo it (a published version,
a changed dumps byte format, a rewritten import a user already committed). -->

**Blast Radius:** <!-- small: one helper or a rare option. medium: a common path
(dumps, loads, one option flag). large: every caller (output bytes, install(),
audit rewrite). Say why. -->

## Checklist

- [ ] `PYTHONPATH=src python -W error -m pytest -q` passes
- [ ] CHANGELOG describes the current project version, for user-visible changes
- [ ] `__version__` matches `project.version` in pyproject.toml
- [ ] No AI tool, model or agent credited as an author or co-author
