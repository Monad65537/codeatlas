"""Shared report records. Paths are project-relative POSIX strings."""

from dataclasses import dataclass, field


@dataclass(frozen=True, order=True)
class Diagnostic:
    path: str
    code: str
    message: str
    line: int | None = None


@dataclass(frozen=True)
class Declaration:
    name: str
    qualified_name: str
    kind: str
    is_async: bool
    line: int
    end_line: int


@dataclass
class Import:
    line: int
    scope: str | None
    module: str
    level: int
    member: str | None
    alias: str | None
    resolution: str = "unresolved"
    target: str | None = None
    prior_package_binding: bool = False


@dataclass
class Module:
    path: str
    name: str
    is_package: bool
    lines: int | None = None
    declarations: list[Declaration] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    package_symbols: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    import_indices: list[int]


@dataclass(frozen=True)
class Analysis:
    schema_version: int
    tool_version: str
    complete: bool
    summary: dict[str, int]
    modules: list[Module]
    edges: list[Edge]
    cycles: list[list[str]]
    diagnostics: list[Diagnostic]
