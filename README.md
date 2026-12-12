# CodeAtlas

CodeAtlas inventories Python source files and shows which local modules import one
another. Use it to review package boundaries, find dependency cycles, or export
declarations and import evidence for other tools. The graph approximates static
dependencies. Runtime behavior can differ.

Python 3.12+ · Standard-library runtime · MIT license

## Install from a checkout

Run these commands from the repository root. Use an existing Python 3.12+ virtual
environment if available. Installation needs access to build tools or a local cache.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\codeatlas.exe analyze examples/sample_project --output reports/sample
```

**Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/codeatlas analyze examples/sample_project --output reports/sample
```

## Quick start

With the environment active, try the following commands. Use a fresh output
directory for each run.

```sh
codeatlas --version
python -P -m codeatlas --help
codeatlas analyze examples/sample_project --output reports/parcels
codeatlas analyze . --source-root src --exclude tests --output reports/library --fail-on-cycles
```

The parcel example prints the following summary.

```text
Modules: 4, local edges: 3, cyclic components: 1.
```

All four files parse successfully. They contain 35 physical lines, three functions,
one method and one class. One function is asynchronous. The package initializer
imports `service`. The service imports `rates` to compute postage. The return edge
comes from a type-checking import in `rates`, so the two modules form a static
cycle. `units` is isolated. With `--fail-on-cycles` this example exits 1.

```mermaid
flowchart TD
    n0["parcels (parcels/__init__.py)"]
    n1["parcels.rates (parcels/rates.py)"]
    n2["parcels.service (parcels/service.py)"]
    n3["parcels.units (parcels/units.py)"]
    n0 --> n2
    n1 --> n2
    n2 --> n1
```

## CLI reference

```text
codeatlas analyze PROJECT_PATH --output OUTPUT_DIR
    [--source-root DIR ...] [--exclude NAME ...] [--fail-on-cycles]
```

Use `codeatlas analyze --help` for argument help. Repeat each option with one
value, for example `--source-root src --source-root plugins --exclude tests --exclude docs`.

- **Project and output.** Both accept nonempty absolute paths or paths relative
  to the working directory. The project must be
  an existing directory. Output can be new or existing, inside or outside the
  project, and cannot equal or contain the project. The scan skips the output
  subtree. Existing path components must be directories free of symbolic links
  and Windows reparse points. CodeAtlas checks these before canonicalizing
  existing paths. It compares directory identities when rejecting project
  ancestors and skipping output. A missing output suffix cannot include `..`.
- **Automatic roots.** Scan the entire project. Name files under the top-level
  `src/` relative to that directory and all other files relative to the project.
- **Explicit roots.** Supplying `--source-root` limits discovery to the union of
  the listed directories and replaces automatic naming. Use existing,
  project-relative paths without drive prefixes or `..` components. Use `.` to
  select the project itself. Excluded directories and output are ineligible.
  CodeAtlas uses the on-disk spelling after expanding aliases. A selected
  root that cannot be visited makes the run incomplete.
  For overlapping roots the deepest match wins and each file is counted once.
- **Exclusions.** `--exclude` adds one exact, case-sensitive directory basename
  at every depth below the project. Empty names, separators, `.` and `..` are
  invalid. There is no pattern expansion. Defaults are `.git`, `.venv`, `venv`,
  `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `build`, `dist` and
  `node_modules`.
- **Selection.** Only regular files ending in lowercase `.py` qualify. Links,
  junctions, other reparse points and special files are skipped. An empty
  inventory is valid. Paths in reports use project-relative POSIX separators.

| Exit | Meaning |
| --- | --- |
| 0 | Complete analysis with the requested policy satisfied, or successful help/version |
| 1 | Complete analysis with at least one cyclic component and `--fail-on-cycles` |
| 2 | Invalid arguments, operational failure or incomplete analysis, taking precedence over cycles |

## Reports and counts

Each successful write creates three UTF-8 files with LF endings. The same source
tree, options, tool and interpreter produce reproducible reports, with one
relocation exception. If the project directory itself is a selected package
root with `__init__.py`, its directory name supplies the package name. Renaming
`mylib/` to `mylib-main/` changes that prefix and may change absolute import
matches. For checkout-independent names place the named package below a
stable source root such as `src/`. Python grammar, diagnostics and the
standard-library list can vary across interpreter versions.

- **analysis.json** contains schema version `1`, `tool_version`, `complete`,
  `summary`, `modules`, `edges`, `cycles` and `diagnostics`. The schema field is
  `schema_version`. Paths serve as graph IDs throughout.
- **report.md** contains the status, metrics, inventory, directed edges, cyclic
  groups, diagnostics and limitations. Variable text uses code spans with
  JSON-style escapes for non-ASCII, controls and Markdown-sensitive characters.
- **dependencies.mmd** is a Mermaid flowchart. Nodes use sequential IDs in
  path order. Labels include names and paths. Characters outside ASCII letters,
  digits, underscores, dots, slashes and hyphens in input are encoded as
  `~HEX~` Unicode code points. Incomplete graphs include a comment.

CodeAtlas streams the reports, exclusively creates each file and
writes JSON last. A collision with any report name fails the run. Other files in
the directory are allowed. On a handled failure CodeAtlas attempts to remove
only files created by that write. New directories can remain empty. The set
is not an atomic filesystem transaction.
After an interruption or storage failure, use a fresh directory and check the
exit status and JSON completeness before consuming results.

### JSON records

Each module contains `path`, `name`, `is_package`, `lines`, `package_symbols`,
`declarations` and `imports`. Failed files retain their identities with null
`lines` and empty lists. Diagnostics contain `path`, `code`, `message` and an
optional line number in `line`. Any diagnostic sets `complete` to false.
Discovery failures can leave the total number of files on disk unknown.

- `discovered_files = analyzed_files + failed_files = modules`. Each discovered
  file contributes one vertex, even after a parse failure or name collision.
  Files left unprocessed after an aggregate extraction limit count as failed.
  Directory errors and duplicate names do not increment `failed_files`.
- `physical_lines` counts decoded lines of successfully analyzed files, including
  blank and comment lines. Empty and BOM-only UTF-8 files count as zero. CRLF, CR and LF delimit lines. A final unterminated line counts once.
- Declaration records give `name`, dotted lexical `qualified_name`, `kind`,
  `is_async`, and inclusive one-based `line` and `end_line` from the AST. The
  start is the definition line, excluding decorators. Every class contributes
  to `classes`. A function whose nearest enclosing declaration is a class
  contributes to `methods`. All other function definitions contribute to
  `functions`, including functions inside methods. Control-flow blocks do not
  create scopes. Lambdas are excluded. The three counts are disjoint.
  `async_declarations` overlaps functions and methods.
- Each imported name has a record with statement `line`, enclosing qualified
  `scope` (null at module level), `module`, leading dot count `level`, `member`
  (null for plain imports), `alias`, `resolution` and nullable target path
  `target`. For from-imports, `prior_package_binding` records whether the
  initializer has already directly defined or assigned that member name in
  lexical order. An empty module string represents forms like `from . import x`.
- `local_edges` counts unique ordered `source` and `target` path pairs.
  `import_indices` are zero-based positions in the source module's imports.
  `cyclic_components` counts groups in `cycles`, each a sorted list of paths.
  A group can contain many distinct cycles.

## How resolution works

1. Strip `.py`, join path components with dots and drop a final `__init__`
   for package initializers. If the selected root itself contains an inventoried
   `__init__.py`, prepend the root directory name. For example,
   `src/shop/__init__.py` becomes `shop` and `src/shop/cart.py` becomes
   `shop.cart`. Names are derived mechanically, including unusual filenames.
2. Index every discovered file by name. Duplicate identities generate diagnostics
   for all conflicting paths. A lookup that encounters multiple candidates is
   `ambiguous` and contributes no edge. This includes `pkg.py` alongside
   `pkg/__init__.py` and ambiguous ancestors. The model conservatively leaves
   search precedence undecided. Unique files can still resolve.
3. Plain imports look up the full dotted name. Aliases affect only the import
   record. For relative imports start at the current package, using the full
   name for an initializer and the parent name otherwise. Each dot after the
   first moves up one package. Missing context and beyond-root climbs stay
   `unresolved`.
4. For `from base import member`, an indexed ordinary module is the target.
   For a package, direct class and function definitions and simple named
   assignments with values in its initializer populate `package_symbols`.
   These members target the package. For module-scope imports from the
   initializer itself, only earlier direct bindings apply, including on the same
   line. Nested scopes use the full symbol set. Otherwise prefer an indexed
   `base.member` child, also allowing a child when the base has no file.
   Fall back to the indexed base. Stars use only the base. No child is invented
   for a symbol. A lookup that falls back to the current package initializer
   is left unresolved to avoid a spurious self-edge. Explicit `import self_name`
   edges count as self-loops, as does `from pkg import sub` in `pkg/sub.py`.
   A graph self-dependency alone cannot establish a runtime failure. A child
   match adds only the direct child edge, omitting implicit initializer calls.
5. A unique local match is `local`. For unmatched absolute imports, a top-level
   name in `sys.stdlib_module_names` with no indexed top-level module is a
   `stdlib_candidate`. All other misses are `unresolved`. These classifications
   do not assert installation or trigger diagnostics. Without an indexed top-level
   module or package, a standard-library name also takes priority over
   namespace-like descendants, including `json/encoder.py`. Relative lookups
   blocked this way stay unresolved. An ordinary indexed module blocks dotted
   lookups below it. Other namespace-like children can match by path.

## Architecture and limits

`cli` validates options through `discovery`. The `pipeline` coordinates a sorted
inventory, `analyzer` AST traversal, indexed `resolver` lookups and `graph`
analysis. `models` holds the shared records. All renderers in `reports` use the
same result. Edges run from importer to imported module. Isolated files remain
vertices. Iterative Kosaraju traversal computes finishing order, then collects
strongly connected components on the reversed graph. It retains groups of
size two or more and singletons with a self-edge. Traversal takes O(V + E)
time and space for V vertices and E unique edges. Canonical vertex, component
and edge sorting adds up to O(V log V + E log E) time for fixed-size keys.

Discovery visits sorted entries before descending into sorted children.
Limits are fixed per run to bound work and report amplification.

| Resource | Limit | Behavior on excess |
| --- | ---: | --- |
| Directory entries across all listings | 100,000 | Stop before processing the overflowing listing |
| Python files | 10,000 | Stop discovery |
| Raw source per file | 2 MiB | Skip file and continue |
| Raw source across files | 64 MiB | Stop reading |
| Declarations, import aliases and distinct package symbols combined | 100,000 | Stop extraction |
| Qualified declaration names combined | 16,777,216 characters | Stop extraction |
| Three UTF-8 reports combined | 32 MiB | Abort publication and roll back created files |

Listing and read checks allow one extra entry or byte to detect overflow.
Listed names include excluded entries. Bytes read from oversized files consume
the total budget. An import with many aliases can produce much more output than
input. Output size is checked as chunks are encoded. Every limit exits 2.
Discovery and extraction limits yield incomplete reports where possible.
The output limit is reported on stderr.

Read, listing, metadata, decoding and parser errors produce diagnostics.
The analyzer uses Python encoding detection, including UTF-8 BOMs and coding
declarations. Warnings are suppressed just during decoding and AST parsing,
including when the caller escalates warnings. Syntax errors remain failures.
The iterative statement walk skips expressions. CPython parser limits still
apply. A parser memory or recursion exception yields a per-file diagnostic
when resources permit. Actual process-wide exhaustion can prevent recovery.

### Security and interpretation

Use the installed console script or `python -P -m codeatlas` with a trusted
interpreter, installation and import path. Prefer absolute paths to trusted
executables when working inside an unfamiliar checkout. Under these conditions
CodeAtlas reads local source without deliberately executing or importing the
analyzed files. Analysis requires no network access.

**Plain `python -m codeatlas` is unsupported.** Python can search the working
directory before the installed package. It can select a local `codeatlas.py`
before the genuine entry point runs. When reached, the genuine module entry
point requires Python's safe-path flag and exits 2 without loading the CLI if
it is absent. That check cannot undo startup code. Even a source encoding can
trigger imports, for example the IDNA codec loads `stringprep`. Keep untrusted
directories off the import path, including through `PYTHONPATH`, startup
hooks, `.pth` files and editable installations. The safe-path flag alone
cannot secure a compromised environment. Use a separate trusted environment
for unfamiliar projects and avoid installing them to analyze them.

CodeAtlas is not a sandbox. Use a stable snapshot and private output directory.
All existing ancestors must pass link checks, including system temporary paths.
Concurrent path substitution can bypass checks. Hardlinks are regular files and
can expose content shared with paths outside the project. Reports can disclose
names, paths and source-derived diagnostics. Parsing hostile input can exhaust
CPU, stack or memory even with the limits above. Use operating-system isolation
and resource controls for untrusted projects. Mermaid hosts can impose their
own text and edge limits on rendering.

Dynamic imports, import hooks, installed distributions, runtime changes to
`sys.path`, wildcard exports and implicit parent-package execution are outside
the model. Conditional, nested, optional and type-checking imports count even
when never reached. Namespace packages have path-based child lookup only.
Re-exports, tuple unpacking, conditional bindings, attribute shadowing, unusual
filenames and path precedence can make runtime bindings differ. The static
order rule does not model control flow or infer runtime assignments. AST parsing does not perform every compiler check.
Completeness describes coverage of selected files. Skipped links and unresolved
imports do not make a run incomplete. Check selected roots and import records
when interpreting an empty graph.

## Development

Install the development extra from the checkout, then run the same checks used
by the Windows and Ubuntu workflow for Python 3.12, 3.13 and 3.14. The workflow
also builds a wheel and smoke-tests it in a fresh environment.

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
python -m pip check
```

The suite includes the parcel integration example, CLI failure paths, long
graphs and an exhaustive comparison against transitive closure on three vertices.
Filesystem integration tests depend on platform support and link privileges.

## License

[MIT](LICENSE)
