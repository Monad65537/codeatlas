import os
from pathlib import Path

import pytest
from conftest import scan, write

from codeatlas.discovery import validate
from codeatlas.pipeline import analyze
from codeatlas.reports import write_reports


def test_relative_paths(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(project, "lib/a.py")
    monkeypatch.chdir(project.parent)
    expected = scan(project, "lib")
    config = validate(Path("project/lib/.."), Path("project/./reports"), [Path("./lib")], [])
    assert analyze(config) == expected
    with pytest.raises(ValueError):
        validate(project, project / "lib/..", [], [])
    with pytest.raises(ValueError):
        scan(project, "../project/lib")
    if not (project / "LIB").exists():
        with pytest.raises(FileNotFoundError):
            scan(project, "LIB")


def test_checkout_package_exception(tmp_path: Path) -> None:
    for name in ["mylib", "mylib-main"]:
        root = tmp_path / name
        write(root, "__init__.py")
        write(root, "core.py", "from mylib import util")
        write(root, "util.py")
        result = scan(root)
        assert result.modules[0].name == name
        assert len(result.edges) == int(name == "mylib")
        write(root, "src/lib/__init__.py", "from . import util")
        write(root, "src/lib/util.py")
    assert scan(tmp_path / "mylib", "src") == scan(tmp_path / "mylib-main", "src")


def _compare_roots(project: Path, source: str, alias: str, output: Path) -> None:
    write(project, source + "/__init__.py")
    write(project, source + "/core.py")
    write(project, "app/main.py", f"import {source}.core")
    baseline = scan(project, source, "app")
    alternate = scan(project, alias, "app")
    assert baseline.complete and len(baseline.edges) == 1
    assert alternate == baseline
    write_reports(baseline, output / "one")
    write_reports(alternate, output / "two")
    for report in (output / "one").iterdir():
        assert report.read_bytes() == (output / "two" / report.name).read_bytes()


@pytest.mark.skipif(os.name != "nt", reason="Windows case aliases")
def test_windows_case_alias(project: Path) -> None:
    _compare_roots(project, "Mypackage", "MYPACKAGE", project.parent)
    write(project, "Output/invalid.py", "!")
    assert analyze(validate(project, project / "OUTPUT", [], [])).complete
    with pytest.raises(ValueError):
        validate(project, project / "OUTPUT", [Path("Output")], [])


@pytest.mark.skipif(os.name != "nt", reason="Windows short names")
def test_windows_short_alias(tmp_path: Path) -> None:
    import ctypes

    def short(path: Path) -> Path:
        buffer = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
        if not length or Path(buffer.value).name.lower() == path.name.lower():
            pytest.skip("8.3 aliases unavailable")
        return Path(buffer.value)

    root = tmp_path / "LongProjectDirectory"
    package = root / "LongPackageDirectory"
    package.mkdir(parents=True)
    _compare_roots(root, package.name, short(package).name, tmp_path)
    with pytest.raises(ValueError):
        validate(root, short(root), [], [])
    output = root / "LongOutputDirectory"
    write(output, "invalid.py", "!")
    result = analyze(validate(root, short(output), [], []))
    assert result.complete and len(result.modules) == 3
    with pytest.raises(ValueError):
        validate(root, short(output), [Path(output.name)], [])
    with pytest.raises(ValueError):
        validate(root, output, [Path(short(package).name)], [package.name])
