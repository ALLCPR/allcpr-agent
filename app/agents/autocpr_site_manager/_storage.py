"""Concurrency-safe helpers for the local JSONL log stores.

FastAPI runs the sync log endpoints in a worker threadpool, so two requests can
hit the same JSONL file at the same time. The read-modify-write ``patch`` paths
were previously unguarded: a concurrent append during a patch rewrite (or two
patches racing) could drop lines or truncate the file.

These helpers give every store a per-path re-entrant lock so appends and rewrites
serialize against each other, and an atomic rewrite (temp file + ``os.replace``)
so an interrupted write can never leave a half-written log behind. The lock is a
``threading`` lock, which is correct for the single-process uvicorn deployment; if
the app is ever run with multiple worker processes, switch to an OS file lock.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, Iterable

_LOCKS_GUARD = threading.Lock()
_LOCKS: Dict[str, threading.RLock] = {}


def file_lock(path: Path) -> threading.RLock:
    """Return the process-wide re-entrant lock for ``path`` (created on demand)."""
    key = str(Path(path).resolve())
    with _LOCKS_GUARD:
        lock = _LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[key] = lock
        return lock


def append_line(path: Path, obj: Dict[str, Any]) -> None:
    """Append one JSON object as a line, serialized against concurrent rewrites."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    with file_lock(path):
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line)


def rewrite_lines(path: Path, objs: Iterable[Dict[str, Any]]) -> None:
    """Atomically replace the file with ``objs`` (one JSON object per line).

    Writes to a temp file in the same directory then ``os.replace`` swaps it in,
    so a crash mid-write leaves the previous file intact. Held under the per-path
    lock so it never interleaves with an append or another rewrite.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
        for obj in objs
    ]
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    with file_lock(path):
        with tmp.open("w", encoding="utf-8") as fh:
            fh.writelines(lines)
        os.replace(tmp, path)
