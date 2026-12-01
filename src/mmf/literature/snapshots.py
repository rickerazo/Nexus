"""Saved search results: a rerun reads the snapshot instead of searching again, so the evidence is fixed."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from mmf.schemas.literature import SearchSnapshot


def snapshot_key(engine: str, query: str, n: int) -> str:
    return hashlib.sha256(f"{engine}␟{n}␟{query.strip()}".encode()).hexdigest()


class SnapshotStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path(self, engine: str, query: str, n: int) -> Path:
        return self.root / engine / f"{snapshot_key(engine, query, n)[:24]}.json"

    def get(self, engine: str, query: str, n: int) -> SearchSnapshot | None:
        p = self.path(engine, query, n)
        return SearchSnapshot.model_validate_json(p.read_text()) if p.exists() else None

    def fetch(self, engine: str, query: str, n: int, search: Callable[[str, int], SearchSnapshot]) -> SearchSnapshot:
        """The saved snapshot, or a new search that is then saved."""
        snap = self.get(engine, query, n)
        if snap is None:
            snap = search(query, n)
            p = self.path(engine, query, n)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(snap.model_dump_json(indent=1))
        return snap

    def sha256(self, engine: str, query: str, n: int) -> str:
        p = self.path(engine, query, n)
        return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""
