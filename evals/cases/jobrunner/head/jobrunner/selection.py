"""Choosing which jobs of a graph a run executes."""

from __future__ import annotations

from typing import Iterable

from jobrunner.errors import SelectionError
from jobrunner.graph import Graph


def select(
    graph: Graph,
    names: Iterable[str] = (),
    tags: Iterable[str] = (),
    with_deps: bool = True,
    exclude: Iterable[str] = (),
) -> list[str]:
    """Names of the selected jobs, in topological order.

    No names and no tags selects every job. ``with_deps`` adds every job the selected ones depend
    on. ``exclude`` removes jobs after that (their dependents then wait for them; see
    ``Runner.run``).
    """
    names, tags, exclude = list(names), list(tags), set(exclude)
    unknown = [n for n in [*names, *exclude] if n not in graph]
    if unknown:
        raise SelectionError("unknown job(s): " + ", ".join(unknown))
    known_tags = {tag for job in graph for tag in job.tags}
    bad_tags = [t for t in tags if t not in known_tags]
    if bad_tags:
        raise SelectionError("unknown tag(s): " + ", ".join(bad_tags))
    if not names and not tags:
        chosen = set(graph.names())
    else:
        chosen = set(names) | {job.name for job in graph if job.tags & set(tags)}
    if with_deps:
        for name in list(chosen):
            chosen |= graph.ancestors(name)
    chosen -= exclude
    return [job.name for job in graph.topological_order() if job.name in chosen]


def describe_selection(graph: Graph, selected: list[str]) -> str:
    left_out = len(graph) - len(selected)
    text = f"{len(selected)} job(s) selected"
    return text + (f", {left_out} left out" if left_out else "")
