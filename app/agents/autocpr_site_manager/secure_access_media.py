"""Staff-gated Section 21 access/wayfinding media (ICPIS SOP §21).

These are site access photos (doors, lockboxes, wayfinding, camera positions).
They live OUTSIDE ``app/web/static`` on purpose: static files are served
ungated, while these images are only reachable through the staff-token-gated
``/api/secure-media`` endpoint. The index carries curated captions from the
master SOP; no image analysis is performed.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

PACKAGE_ROOT = Path(__file__).resolve().parent
MEDIA_DIR = PACKAGE_ROOT / "secure_media"
INDEX_PATH = PACKAGE_ROOT / "sop_secure_media_index.json"
URL_PREFIX = "/api/secure-media"

# Question/context wording that pins the media to one site. When no site is
# named, staff see both sites' photos (it is a staff-only view anyway).
_SITE_HINTS: Dict[str, tuple] = {
    "santa_clara": ("santa clara", "patrick henry", "suite 3", "3200"),
    "newark": ("newark", "central ave", "dobe", "8407", "2018"),
}


@lru_cache(maxsize=1)
def _index() -> List[Dict[str, Any]]:
    try:
        payload = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [item for item in payload.get("items", []) if isinstance(item, dict)]


def resolve_file(name: str) -> Optional[Path]:
    """Map an indexed filename to its on-disk path.

    Only names present in the committed index resolve — no path traversal, and
    nothing outside the secure media directory can ever be served.
    """
    for item in _index():
        if item.get("file") == name:
            path = MEDIA_DIR / name
            return path if path.is_file() else None
    return None


def _matched_sites(question: str, context: Optional[Dict[str, Any]]) -> List[str]:
    text = (question or "").lower()
    ctx = context or {}
    for key in ("site", "location", "address", "building", "city"):
        text += " " + str(ctx.get(key) or "").lower()
    hits = [site for site, hints in _SITE_HINTS.items() if any(h in text for h in hints)]
    return hits or list(_SITE_HINTS)


def access_media(
    question: str,
    context: Optional[Dict[str, Any]] = None,
    *,
    unlocked: bool,
    limit: int = 8,
) -> List[Dict[str, str]]:
    """Return staff-gated §21 access/wayfinding image refs; [] when locked.

    The URLs point at the gated endpoint, so even a leaked API response body
    yields no image bytes without a valid, unexpired staff token.
    """
    if not unlocked:
        return []
    sites = _matched_sites(question, context)
    out: List[Dict[str, str]] = []
    for item in _index():
        if item.get("site") not in sites:
            continue
        out.append({
            "id": str(item.get("id", "")),
            "site": str(item.get("site", "")),
            "url": f"{URL_PREFIX}/{item.get('file', '')}",
            "title": str(item.get("title", "")),
            "caption": str(item.get("caption", "")),
            "section": str(item.get("section", "")),
        })
        if len(out) >= limit:
            break
    return out
