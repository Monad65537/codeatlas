"""Build one consistent result shared by every report."""

from collections import Counter

from . import __version__
from .analyzer import Budget, analyze_file
from .discovery import Scan, discover
from .graph import cyclic_components
from .models import Analysis, Diagnostic
from .resolver import resolve


def analyze(scan: Scan) -> Analysis:
    diagnostics: list[Diagnostic] = []
    modules = discover(scan, diagnostics)
    counts: Counter[str] = Counter()
    budget = Budget()
    for module in modules:
        error = analyze_file(scan.project, module, budget)
        if error:
            diagnostics.append(error)
            if budget.exhausted:
                break
            continue
        counts["analyzed"] += 1
        counts["lines"] += module.lines or 0
        for declaration in module.declarations:
            counts[declaration.kind] += 1
            counts["async"] += declaration.is_async

    edges = resolve(modules, diagnostics)
    cycles = cyclic_components((module.path for module in modules), edges)
    summary = {
        "discovered_files": len(modules),
        "analyzed_files": counts["analyzed"],
        "failed_files": len(modules) - counts["analyzed"],
        "modules": len(modules),
        "functions": counts["function"],
        "methods": counts["method"],
        "classes": counts["class"],
        "async_declarations": counts["async"],
        "physical_lines": counts["lines"],
        "local_edges": len(edges),
        "cyclic_components": len(cycles),
    }
    return Analysis(
        1, __version__, not diagnostics, summary, modules, edges, cycles, sorted(diagnostics)
    )
