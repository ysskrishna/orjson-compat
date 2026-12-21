# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Link to the published PyPI package and download stats from the README.

## [1.0.0] - 2026-12-21

### Added

- The orjson 3.x API (`dumps`, `loads`, `OPT_*`, `Fragment`, `JSONEncodeError`, `JSONDecodeError`) on the standard library `json` module, byte-compatible with orjson 3.13.0 (see README for the known differences).
- `orjson-compat audit [--fix] [--json]` and `install()`.
