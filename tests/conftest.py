from pathlib import Path

import pytest

from codeatlas.discovery import validate
from codeatlas.models import Analysis
from codeatlas.pipeline import analyze


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    return root


def write(root: Path, name: str, content: str | bytes = "") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode() if isinstance(content, str) else content)
    return path


def scan(root: Path, *roots: str) -> Analysis:
    return analyze(validate(root, root / "reports", list(map(Path, roots)), []))
