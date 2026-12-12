from pathlib import Path

from conftest import scan, write


def test_import_forms_and_evidence(project: Path) -> None:
    write(project, "pkg/__init__.py", "from . import util, missing")
    write(project, "pkg/util.py", "VALUE = 1")
    write(project, "pkg/sub/__init__.py", "from .. import util")
    write(
        project,
        "pkg/sub/app.py",
        """import pkg.util as u, sys, elsewhere
from pkg import util
from pkg.util import VALUE as v
from .. import util
from . import helper
from ...pkg import util
from ..sub import helper
from pkg import VERSION
from pkg.util import *
""",
    )
    write(project, "pkg/sub/helper.py")
    result = scan(project)
    assert result.complete and not result.cycles
    assert [(e.source, e.target, e.import_indices) for e in result.edges] == [
        ("pkg/__init__.py", "pkg/util.py", [0]),
        ("pkg/sub/__init__.py", "pkg/util.py", [0]),
        ("pkg/sub/app.py", "pkg/__init__.py", [9]),
        ("pkg/sub/app.py", "pkg/sub/helper.py", [6, 8]),
        ("pkg/sub/app.py", "pkg/util.py", [0, 3, 4, 5, 10]),
    ]
    records = next(m.imports for m in result.modules if m.name == "pkg.sub.app")
    assert records[0].alias == "u"
    assert records[1].resolution == "stdlib_candidate"
    assert records[2].resolution == records[7].resolution == "unresolved"
    assert records[4].member == "VALUE" and records[4].alias == "v"
    assert records[5].level == 2


def test_module_symbol_and_shadowing(project: Path) -> None:
    write(project, "json.py", "def loads(): pass")
    write(project, "json/loads.py")
    write(project, "app.py", "from json import loads\nimport json\nimport json.missing")
    result = scan(project)
    assert [(e.target, e.import_indices) for e in result.edges] == [("json.py", [0, 1])]
    assert result.modules[0].imports[2].resolution == "unresolved"


def test_package_attributes_shadow_matching_files(project: Path) -> None:
    write(project, "pkg/__init__.py", "def api(): pass\nconfig = {}")
    write(project, "pkg/api.py")
    write(project, "pkg/config.py")
    write(project, "client.py", "from pkg import api, config\nimport pkg.api")
    assert [(e.target, e.import_indices) for e in scan(project).edges] == [
        ("pkg/__init__.py", [0, 1]),
        ("pkg/api.py", [2]),
    ]


def test_duplicate_module_identity(project: Path) -> None:
    for name in ("a/tool.py", "b/tool.py"):
        write(project, name)
    write(project, "a/client.py", "import tool\nfrom tool import f")
    result = scan(project, "b", "a")
    assert not result.complete and not result.edges
    assert [d.path for d in result.diagnostics] == ["a/tool.py", "b/tool.py"]
    assert all(i.resolution == "ambiguous" for i in result.modules[0].imports)
    assert result.summary["analyzed_files"] == result.summary["modules"] == 3


def test_disconnected_cycles(project: Path) -> None:
    for name, targets in {
        "a": "b",
        "b": "a, c",
        "c": "d",
        "d": "e",
        "e": "c",
        "f": "f",
    }.items():
        write(project, name + ".py", "import " + targets)
    write(project, "alone.py")
    result = scan(project)
    assert result.cycles == [["a.py", "b.py"], ["c.py", "d.py", "e.py"], ["f.py"]]
    assert result.summary["modules"] == 7


def test_namespace_precedence(project: Path) -> None:
    for file in [
        "json/encoder.py",
        "email/mime/text.py",
        "utils.py",
        "utils/helpers.py",
        "lib/plugin.py",
        "logging/__init__.py",
        "logging/config.py",
    ]:
        write(project, "src/" + file)
    write(
        project,
        "src/app.py",
        """import json, json.encoder
from json import encoder
from email.mime import text
import utils.helpers
from utils.helpers import x
import lib.plugin
from logging import config
""",
    )
    for result in (scan(project), scan(project, "src")):
        assert result.complete
        assert [i.resolution for i in result.modules[0].imports] == ["stdlib_candidate"] * 4 + [
            "unresolved"
        ] * 2 + ["local"] * 2
        assert [e.target for e in result.edges] == [
            "src/lib/plugin.py",
            "src/logging/config.py",
        ]


def test_initializer_statement_order(project: Path) -> None:
    write(
        project,
        "pkg/__init__.py",
        "from . import a; a = 1\nb = 2; from . import b\nfrom . import a",
    )
    write(project, "pkg/a.py")
    write(project, "pkg/b.py")
    write(project, "client.py", "from pkg import a")
    result = scan(project)
    assert [(e.source, e.target, e.import_indices) for e in result.edges] == [
        ("client.py", "pkg/__init__.py", [0]),
        ("pkg/__init__.py", "pkg/a.py", [0]),
    ]
    assert [i.resolution for i in result.modules[1].imports] == [
        "local",
        "unresolved",
        "unresolved",
    ]


def test_collision_and_explicit_child_self_loop(project: Path) -> None:
    write(project, "pkg/__init__.py")
    write(project, "pkg/sub.py", "from pkg import sub")
    result = scan(project)
    assert result.complete and result.cycles == [["pkg/sub.py"]]
    assert [e.target for e in result.edges] == ["pkg/sub.py"]
    write(project, "pkg.py")
    write(project, "client.py", "import pkg.sub")
    result = scan(project)
    assert not result.complete and not result.edges
    assert [d.code for d in result.diagnostics] == ["duplicate_module"] * 2
    assert result.modules[0].imports[0].resolution == "ambiguous"
