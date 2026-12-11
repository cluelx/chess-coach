"""Explicit integration boundary for independently delivered phase-five modules.

Adapters are installed by application code, never discovered/executed from experiment
directories. Missing providers are reported honestly rather than emulated.
"""
from typing import Protocol, Any


class OpeningMatcher(Protocol):
    def identify(self, pgn: str) -> dict[str, Any]: ...


class QueryExpander(Protocol):
    def expand_query(self, text: str) -> dict[str, Any]: ...


class TutorialIndex(Protocol):
    def search(self, query: str, *, limit: int, offset: int) -> dict[str, Any]: ...


class Extensions:
    def __init__(self):
        self.openings: OpeningMatcher | None = None
        self.terms: QueryExpander | None = None
        self.tutorials: TutorialIndex | None = None

    def capabilities(self):
        return {name: {"available": getattr(self, name) is not None,
                       "status": "ready" if getattr(self, name) is not None else "not_integrated"}
                for name in ("openings", "terms", "tutorials")}


extensions = Extensions()
