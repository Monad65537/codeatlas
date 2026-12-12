# CodeAtlas 0.1.0 quality assurance

The development and verification process included AI-assisted implementation, code review, and adversarial testing. These records describe local engineering verification and do not constitute an external certified security audit.

## Local verification

The final release-candidate checks ran on Windows with Python 3.12.10.

| Check | Result |
| --- | --- |
| pytest | 50 passed, 1 skipped. The host lacked the privilege to create a real symbolic link. |
| Ruff 0.17.7 lint and format checks | Passed |
| pip dependency check | Passed after refreshing the editable install and checking metadata against `pyproject.toml` |
| Console and safe-path module entry points | Version and help checks passed |
| Fresh wheel | Archive inspected and installed offline with `--no-deps` in a clean environment. Both entry points reported 0.1.0, and the installed console analyzed the sample successfully. |

- Graph correctness was checked against independent reachability calculations on
  all 512 directed three-vertex graphs and 3,000 seeded graphs with shuffled
  input reruns. A 10,000-vertex chain and ring exercised iterative traversal.
- Fresh sample runs produced byte-identical JSON, Markdown and Mermaid reports
  across cycle-policy settings. The reports agreed on the four modules, three
  edges and one cycle between `parcels.rates` and `parcels.service`. The sample
  exited 0 by default and 1 with cycle enforcement. An output collision exited 2
  and preserved the existing reports. Library self-analysis found 10 modules,
  16 local edges and zero cycles.
- Subprocess tests checked that the installed console and
  `python -P -m codeatlas` left marker files absent when analyzing fixtures
  containing shadow modules and an IDNA encoding cookie. Tests also exercise
  parser failures, resource limits, report rollback and Windows path aliases.
- The pre-publication review recorded **11 findings fixed, 5 documented
  limitations and 2 accepted nonblocking risks**.

## Scope and remaining checks

Static resolution approximates runtime imports. It has limited visibility into
dynamic imports, conditional bindings and namespace packages. The analysis
requires a trusted interpreter, installation and import path. OS isolation is
needed for sandboxing. Filesystem checks assume a stable tree and report
publication can leave empty directories after rollback. See the
[README](README.md) for the full scope and limits.

Hosted CI is pending for Windows and Ubuntu on Python 3.12, 3.13 and 3.14. The
initial local checks establish evidence for this candidate on Windows. A
previous remediation run also passed on Windows Python 3.14.7 with one symlink
skip.
