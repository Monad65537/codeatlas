# Changelog

## 0.1.0 — Unreleased

- Added the `codeatlas analyze` CLI with configurable source roots, directory
  exclusions and an optional cycle policy.
- Added Python declaration and import inventories, local dependency resolution
  and iterative strongly connected component detection.
- Added JSON schema version 1, Markdown summaries and Mermaid graphs with
  diagnostics for incomplete scans.
- Support the installed console script and `python -P -m codeatlas`. Static
  analysis reads source without deliberately importing or executing it when the
  interpreter, installation and import path are trusted.
- Limit directory entries, total source bytes, extracted records and report
  bytes alongside the per-file and file-count limits.
- Handle deep ASTs iteratively, report parser resource failures as incomplete,
  and isolate parser warnings from caller settings.
- Canonicalize source roots and output paths across Windows aliases, and report
  missing source roots and operational errors with clear diagnostics.
