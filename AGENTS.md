# Working on CodeAtlas

- Use Python 3.12+ in a virtual environment. On Windows invoke
  `.venv\Scripts\python.exe` directly. Install with `python -m pip install -e ".[dev]"`.
- Keep the runtime standard-library-only. Never load or execute analyzed code.
- Preserve deterministic path ordering, explicit diagnostics, exit-code precedence
  and exclusive report creation. Keep public interfaces typed.
- Update the README and regression tests together when changing resolution,
  schema or counting rules. Use a fresh directory for each analysis.
- Run `python -m pytest -q`, `python -m ruff check .`, `python -m ruff format --check .`
  and `python -m pip check`. Verify the bundled example with both policy settings.
- Keep generated reports, caches and environments out of Git.
