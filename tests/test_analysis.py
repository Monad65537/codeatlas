import codecs
import os
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import scan, write

from codeatlas import analyzer, discovery
from codeatlas.discovery import EXCLUDED, validate
from codeatlas.pipeline import analyze


def test_automatic_layout_and_exclusions(project: Path) -> None:
    for name in [*EXCLUDED, "scratch", "reports", "nested/scratch"]:
        write(project, name + "/ignored.py", "!")
    for name in ["src/lib/core.py", "src/lib/__init__.py", "tool.py", "tool.pyi", "x.PY"]:
        write(project, name)
    result = analyze(validate(project, project / "reports", [], ["scratch"]))
    assert result.complete
    assert [(m.path, m.name) for m in result.modules] == [
        ("src/lib/__init__.py", "lib"),
        ("src/lib/core.py", "lib.core"),
        ("tool.py", "tool"),
    ]


def test_package_as_project(project: Path) -> None:
    write(project, "__init__.py", "from . import x")
    write(project, "x.py")
    result = scan(project)
    assert [m.name for m in result.modules] == ["project", "project.x"]
    assert result.edges[0].target == "x.py"


def test_explicit_nested_roots(project: Path) -> None:
    write(project, "skip.py", "!")
    write(project, "lib/a.py", "import b")
    write(project, "lib/sub/b.py")
    result = scan(project, "lib", "lib/sub")
    assert result.complete
    assert [m.name for m in result.modules] == ["a", "b"]
    assert result.edges[0].target == "lib/sub/b.py"


def test_links(project: Path) -> None:
    target = write(project.parent, "external/x.py", "!")
    try:
        (project / "external").symlink_to(target.parent, target_is_directory=True)
        (project / "x.py").symlink_to(target)
        (project / "loop").symlink_to(project, target_is_directory=True)
    except (PermissionError, NotImplementedError) as exc:
        pytest.skip(f"Cannot create symlinks on this host: {exc}")
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        pytest.skip(f"Cannot create symlinks on this host: {exc}")
    assert scan(project).modules == []
    with pytest.raises(ValueError):
        scan(project, "external")


@pytest.mark.skipif(os.name != "nt", reason="Windows junctions")
def test_reparse_directory(project: Path) -> None:
    import _winapi

    target = write(project.parent, "external/hidden.py", "!")
    junction = project / "junction"
    try:
        _winapi.CreateJunction(str(target.parent), str(junction))
    except PermissionError as exc:
        pytest.skip(f"Junction creation denied on this host: {exc}")
    assert junction.is_junction()
    assert scan(project).modules == []
    with pytest.raises(ValueError):
        scan(project, "junction")
    with pytest.raises(ValueError):
        validate(project, junction / "output", [], [])


def test_link_metadata(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(project, "file.py", "!")
    write(project, "dir/bad.py", "!")
    write(project, "junction/bad.py", "!")
    original = Path.lstat

    def metadata(path: Path) -> os.stat_result | SimpleNamespace:
        if path.parent == project and path.name in {"dir", "file.py"}:
            return SimpleNamespace(st_mode=stat.S_IFLNK)
        if path == project / "junction":
            return SimpleNamespace(
                st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT
            )
        return original(path)

    monkeypatch.setattr(Path, "lstat", metadata)
    assert scan(project).modules == []


def test_limits(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(discovery, "MAX_FILES", 2)
    write(project, "c.py")
    write(project, "a.py", b"#" * analyzer.MAX_BYTES + b"x")
    write(project, "b.py", "pass")
    result = scan(project)
    assert not result.complete
    assert {d.code for d in result.diagnostics} == {"size_limit", "file_limit"}
    assert result.summary["analyzed_files"] == result.summary["failed_files"] == 1
    assert [m.name for m in result.modules] == ["a", "b"]


def test_io_failures(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bad = write(project, "private.py")
    hidden = write(project, "hidden/code.py")
    write(project, "ok.py", "pass")
    original_open, original_scan = Path.open, os.scandir

    def guarded_open(path: Path, *args, **kwargs):
        if path == bad:
            raise PermissionError
        return original_open(path, *args, **kwargs)

    def guarded_scan(path: Path):
        if path == hidden.parent:
            raise PermissionError
        return original_scan(path)

    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(os, "scandir", guarded_scan)
    result = scan(project)
    assert not result.complete
    assert [(d.path, d.code) for d in result.diagnostics] == [
        ("hidden", "directory_error"),
        ("private.py", "read_error"),
    ]
    assert result.summary["analyzed_files"] == 1
    assert result.summary["failed_files"] == 1


def test_encoding_and_physical_lines(project: Path) -> None:
    write(project, "latin.py", b"# coding: latin-1\r\n\r\ndef caf\xe9(): pass")
    write(project, "bom.py", codecs.BOM_UTF8 + b"# note\rpass\r")
    write(project, "empty.py")
    write(project, "bad.py", b"# encoding: ascii\n# \xff")
    write(project, "unknown.py", b"# coding: unknown-codec")
    write(project, "invalid.py", "def wrong(:")
    result = scan(project)
    assert not result.complete
    assert [d.code for d in result.diagnostics] == [
        "encoding_error",
        "parse_error",
        "encoding_error",
    ]
    assert result.summary["physical_lines"] == 5
    assert result.summary["analyzed_files"] == result.summary["failed_files"] == 3
    latin = next(m for m in result.modules if m.name == "latin")
    assert latin.declarations[0].name == "café"


def test_recursion_limit(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(project, "deep.py", "pass")

    def too_deep(*args, **kwargs):
        raise RecursionError

    monkeypatch.setattr(analyzer._Visitor, "visit", too_deep)
    result = scan(project)
    assert result.diagnostics[0].code == "recursion_error"
    assert not result.complete


def test_lexical_scopes(project: Path) -> None:
    write(
        project,
        "nest.py",
        """import sys
class A:
    if True:
        async def run(self):
            import os
            def helper():
                class B:
                    def method(self): pass
                return B
            return helper()
async def top(): pass
""",
    )
    result = scan(project)
    module = result.modules[0]
    assert [(d.qualified_name, d.kind, d.is_async) for d in module.declarations] == [
        ("A", "class", False),
        ("A.run", "method", True),
        ("A.run.helper", "function", False),
        ("A.run.helper.B", "class", False),
        ("A.run.helper.B.method", "method", False),
        ("top", "function", True),
    ]
    assert (module.declarations[1].line, module.declarations[1].end_line) == (4, 10)
    assert [(i.line, i.scope) for i in module.imports] == [(1, None), (5, "A.run")]
    for key in ("classes", "functions", "methods", "async_declarations"):
        assert result.summary[key] == 2


def test_deep_compilable_fixtures(project: Path) -> None:
    files = {
        "chain.py": "q = query" + ".filter(x=1)" * 300,
        "dispatch.py": "if x: pass\n" + "elif x: pass\n" * 600 + "else:\n    import deep",
        "total.py": "TOTAL = " + " + ".join(f"v{i}" for i in range(600)),
    }
    for filename, data in files.items():
        source = data + "\ndef outer():\n    def inner(): import nested\n"
        compile(source, filename, "exec")
        write(project, filename, source)
    result = scan(project)
    assert result.complete and result.summary["functions"] == 6
    for module in result.modules:
        assert module.imports[-1].scope == "outer.inner"
    assert result.modules[1].imports[0].module == "deep"


def test_statement_blocks(project: Path) -> None:
    source = """class A:
    async def run(self):
        try:
            for i in [x for x in items]:
                match i:
                    case 1:
                        import child
                    case _:
                        def inner(): pass
            else:
                import loop_else
        except Exception:
            class Handler:
                async def handle(self): import handler
        else:
            import success
        finally:
            import cleanup
"""
    compile(source, "blocks.py", "exec")
    write(project, "blocks.py", source)
    module = scan(project).modules[0]
    assert [(d.qualified_name, d.kind, d.line, d.end_line) for d in module.declarations] == [
        ("A", "class", 1, 18),
        ("A.run", "method", 2, 18),
        ("A.run.inner", "function", 9, 9),
        ("A.run.Handler", "class", 13, 14),
        ("A.run.Handler.handle", "method", 14, 14),
    ]
    assert [(i.module, i.scope, i.line) for i in module.imports] == [
        ("child", "A.run", 7),
        ("loop_else", "A.run", 11),
        ("handler", "A.run.Handler.handle", 14),
        ("success", "A.run", 16),
        ("cleanup", "A.run", 18),
    ]
    assert module.declarations[-1].is_async


def test_decoded_line_count(project: Path) -> None:
    for name, raw in {
        "a": b"",
        "b": codecs.BOM_UTF8,
        "c": b"\n",
        "d": b"x\n",
        "e": b"a\r\nb",
        "f": b"a\rb\r\nc\n",
        "g": "# \u2028\f\v",
    }.items():
        write(project, name + ".py", raw)
    result = scan(project)
    assert result.complete
    assert [m.lines for m in result.modules] == [0, 0, 1, 1, 2, 3, 1]


def test_injected_parser_errors(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(project, "bad.py", "bad")
    write(project, "good.py", "pass")
    original = analyzer.ast.parse
    for error, code in [
        (MemoryError, "parser_memory"),
        (OverflowError, "parse_error"),
        (RecursionError, "recursion_error"),
    ]:

        def parse(text, *args, exc=error, **kwargs):
            if text == "bad":
                raise exc
            return original(text, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(analyzer.ast, "parse", parse)
            result = scan(project)
        assert not result.complete and result.diagnostics[0].code == code
        assert result.modules[1].lines == 1
