"""Resolve against the inventory only. Never ask the import machinery."""

import sys
from collections import defaultdict

from .models import Diagnostic, Edge, Import, Module


def _base_name(source: Module, record: Import) -> str | None:
    if not record.level:
        return record.module
    package = source.name if source.is_package else source.name.rpartition(".")[0]
    parts = package.split(".") if package else []
    if record.level > len(parts):
        return None
    prefix = parts[: len(parts) - record.level + 1]
    if record.module:
        prefix.append(record.module)
    return ".".join(prefix)


def _resolve(
    source: Module,
    record: Import,
    index: dict[str, list[Module]],
    package_symbols: dict[str, set[str]],
) -> None:
    base = _base_name(source, record)
    if not base:
        return
    top = base.partition(".")[0]
    if top in sys.stdlib_module_names and top not in index:
        if not record.level:
            record.resolution = "stdlib_candidate"
        return

    # A namespace portion cannot supply children beneath an ordinary module.
    dot = base.find(".")
    while dot >= 0:
        ancestors = index.get(base[:dot], [])
        if len(ancestors) > 1:
            record.resolution = "ambiguous"
            return
        if ancestors and not ancestors[0].is_package:
            return
        dot = base.find(".", dot + 1)

    candidates = index.get(base, [])
    if len(candidates) > 1:
        record.resolution = "ambiguous"
        return

    if record.member and (not candidates or candidates[0].is_package):
        bound = record.member in package_symbols.get(base, ())
        if base == source.name and record.scope is None:
            bound = record.prior_package_binding
        if record.member != "*" and not bound:
            children = index.get(f"{base}.{record.member}", [])
            if len(children) > 1:
                record.resolution = "ambiguous"
                return
            if children:
                candidates = children
        if candidates and candidates[0] is source and base == source.name:
            # An attribute lookup in the current package is not an explicit self-import.
            return

    if candidates:
        record.resolution = "local"
        record.target = candidates[0].path


def resolve(modules: list[Module], diagnostics: list[Diagnostic]) -> list[Edge]:
    index: dict[str, list[Module]] = defaultdict(list)
    for module in modules:
        index[module.name].append(module)
    for name, candidates in index.items():
        if len(candidates) > 1:
            for candidate in candidates:
                diagnostics.append(
                    Diagnostic(
                        candidate.path, "duplicate_module", f"Ambiguous module name: {name}"
                    )
                )

    evidence: dict[tuple[str, str], list[int]] = defaultdict(list)
    package_symbols = {m.name: set(m.package_symbols) for m in modules if m.is_package}
    for module in modules:
        for position, record in enumerate(module.imports):
            _resolve(module, record, index, package_symbols)
            if record.target is not None:
                evidence[module.path, record.target].append(position)
    return [
        Edge(source, target, indices) for (source, target), indices in sorted(evidence.items())
    ]
