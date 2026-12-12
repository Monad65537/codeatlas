"""Collect lexical declarations and import evidence without loading modules."""

import ast
import io
import tokenize
import warnings
from dataclasses import dataclass
from pathlib import Path

from .models import Declaration, Diagnostic, Import, Module

MAX_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_RECORDS = 100_000
MAX_QUALIFIED_CHARS = 16 * 1024 * 1024


class _RecordLimit(Exception):
    pass


@dataclass
class Budget:
    source_bytes: int = 0
    records: int = 0
    qualified_chars: int = 0
    exhausted: bool = False

    def reserve(self, qualified_length: int = 0) -> None:
        if self.records >= MAX_RECORDS:
            raise _RecordLimit(f"Extraction stopped at {MAX_RECORDS} records")
        self.records += 1
        self.qualified_chars += qualified_length
        if self.qualified_chars > MAX_QUALIFIED_CHARS:
            raise _RecordLimit(f"Qualified names exceed {MAX_QUALIFIED_CHARS} characters")


class _Visitor:
    def __init__(self, package: bool, budget: Budget) -> None:
        self.package = package
        self.budget = budget
        self.symbols: set[str] = set()
        self.declarations: list[Declaration] = []
        self.imports: list[Import] = []

    def _bind(self, name: str) -> None:
        if name not in self.symbols:
            self.budget.reserve()
            self.symbols.add(name)

    def _definition(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
        parent: Declaration | None,
    ) -> Declaration:
        if isinstance(node, ast.ClassDef):
            kind = "class"
        elif parent and parent.kind == "class":
            kind = "method"
        else:
            kind = "function"
        qualified = f"{parent.qualified_name}.{node.name}" if parent else node.name
        self.budget.reserve(len(qualified))
        declaration = Declaration(
            node.name,
            qualified,
            kind,
            isinstance(node, ast.AsyncFunctionDef),
            node.lineno,
            node.end_lineno or node.lineno,
        )
        self.declarations.append(declaration)
        return declaration

    def _imports(self, node: ast.Import | ast.ImportFrom, parent: Declaration | None) -> None:
        scope = parent.qualified_name if parent else None
        for alias in node.names:
            self.budget.reserve()
            if isinstance(node, ast.ImportFrom):
                record = Import(
                    node.lineno,
                    scope,
                    node.module or "",
                    node.level,
                    alias.name,
                    alias.asname,
                    prior_package_binding=alias.name in self.symbols,
                )
            else:
                record = Import(node.lineno, scope, alias.name, 0, None, alias.asname)
            self.imports.append(record)

    def visit(self, tree: ast.Module) -> None:
        # Statements can be nested in handlers and match cases, never in expressions.
        pending: list[tuple[ast.AST, Declaration | None, bool]] = [(tree, None, False)]
        while pending:
            node, parent, direct = pending.pop()
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                if direct and self.package:
                    self._bind(node.name)
                parent = self._definition(node, parent)
            elif isinstance(node, ast.Import | ast.ImportFrom):
                self._imports(node, parent)
                continue
            elif direct and self.package:
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            self._bind(target.id)
                elif (
                    isinstance(node, ast.AnnAssign)
                    and node.value
                    and isinstance(node.target, ast.Name)
                ):
                    self._bind(node.target.id)

            children = [
                child
                for child in ast.iter_child_nodes(node)
                if isinstance(child, ast.stmt | ast.excepthandler | ast.match_case)
            ]
            pending.extend((child, parent, node is tree) for child in reversed(children))


def analyze_file(
    project: Path, module: Module, budget: Budget | None = None
) -> Diagnostic | None:
    if budget is None:
        budget = Budget()
    remaining = MAX_TOTAL_BYTES - budget.source_bytes
    try:
        with (project / module.path).open("rb") as stream:
            source = stream.read(min(MAX_BYTES, remaining) + 1)
    except OSError:
        return Diagnostic(module.path, "read_error", "Cannot read source")
    if len(source) > remaining:
        budget.exhausted = True
        return Diagnostic(
            module.path, "source_limit", f"Total source exceeds {MAX_TOTAL_BYTES} bytes"
        )
    budget.source_bytes += len(source)
    if len(source) > MAX_BYTES:
        return Diagnostic(module.path, "size_limit", f"Source exceeds {MAX_BYTES} bytes")

    source = source.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
            text = source.decode(encoding)
        except (SyntaxError, LookupError, ValueError):
            return Diagnostic(module.path, "encoding_error", "Invalid source encoding")

        try:
            tree = ast.parse(text, filename=module.path)
        except SyntaxError as error:
            return Diagnostic(module.path, "parse_error", error.msg, error.lineno)
        except (ValueError, OverflowError):
            return Diagnostic(module.path, "parse_error", "Invalid source")
        except MemoryError:
            return Diagnostic(module.path, "parser_memory", "Parser stack or memory exhausted")
        except RecursionError:
            return Diagnostic(module.path, "recursion_error", "Python parser recursion limit")

    visitor = _Visitor(module.is_package, budget)
    try:
        visitor.visit(tree)
    except _RecordLimit as error:
        budget.exhausted = True
        return Diagnostic(module.path, "record_limit", str(error))
    except RecursionError:
        return Diagnostic(module.path, "recursion_error", "Extraction recursion limit")

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    module.lines = text.count("\n") + int(bool(text) and not text.endswith("\n"))
    module.package_symbols = sorted(visitor.symbols)
    module.declarations = sorted(visitor.declarations, key=lambda item: item.line)
    module.imports = sorted(visitor.imports, key=lambda item: item.line)
    return None
