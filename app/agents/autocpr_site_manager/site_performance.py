"""Live site-performance rollup for the staff-gated Field Guide.

Rolls up Smart Manikin completion records (site, score, completed_at) per site:
completions this month and last month, average score, and status against the
~31 completed-students/month breakeven from the ALLCPR × AutoCPR settlement
report (核算报告).

Data source, first that exists:
  1. ``$ALLCPR_SM_COMPLETIONS_PATH``
  2. ``data/manual/smart_manikin_completions.json`` — gitignored, real, PII-free
     (only site / score / completed_at / course; no student names or emails)
  3. the committed synthetic sample beside this module (so tests + a fresh clone
     render something without any local data).

The whole card is staff-only in the Field Guide because it is joined to the
breakeven cost basis, which is internal financial detail.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[2]
SAMPLE_PATH = PACKAGE_ROOT / "smart_manikin_completions_sample.json"
DEFAULT_LOCAL_PATH = PROJECT_ROOT / "data" / "manual" / "smart_manikin_completions.json"

# Breakeven basis — ALLCPR × AutoCPR monthly settlement report (核算报告, 2026-07):
#   $45 fixed cost/student (ARC $18 + SaaS $25 + Smart Manikin consumables $2)
#   + $650/mo rent + $416.67/mo build-cost amortization (§8, $10k / 24 mo)
#   => ~31 completed students/month to break even at the ~$82 self-study price.
BREAKEVEN_STUDENTS_PER_MONTH = 31
FIXED_COST_PER_STUDENT = 45
MONTHLY_RENT = 650
MONTHLY_BUILD_AMORTIZATION = 417


def _data_path() -> Optional[Path]:
    env = os.environ.get("ALLCPR_SM_COMPLETIONS_PATH")
    if env and Path(env).exists():
        return Path(env)
    if DEFAULT_LOCAL_PATH.exists():
        return DEFAULT_LOCAL_PATH
    if SAMPLE_PATH.exists():
        return SAMPLE_PATH
    return None


def load_completions() -> List[Dict[str, Any]]:
    path = _data_path()
    if path is None:
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    return [r for r in data if isinstance(r, dict) and r.get("site")]


def _parse_dt(value: Any) -> Optional[datetime]:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _ym(dt: datetime) -> Tuple[int, int]:
    return (dt.year, dt.month)


def _prev_ym(year: int, month: int) -> Tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def site_performance(now: Optional[datetime] = None) -> Dict[str, Any]:
    """Per-site completion rollup relative to ``now`` (defaults to current UTC)."""
    now = now or datetime.now(timezone.utc)
    cur = _ym(now)
    prev = _prev_ym(*cur)

    rows = load_completions()
    by_site: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        site = str(r.get("site") or "").strip()
        if not site:
            continue
        s = by_site.setdefault(
            site,
            {"site": site, "this_month": 0, "prev_month": 0, "total": 0, "_score_sum": 0.0, "_score_n": 0},
        )
        s["total"] += 1
        score = r.get("score")
        if isinstance(score, (int, float)):
            s["_score_sum"] += float(score)
            s["_score_n"] += 1
        dt = _parse_dt(r.get("completed_at"))
        if dt is not None:
            ym = _ym(dt)
            if ym == cur:
                s["this_month"] += 1
            elif ym == prev:
                s["prev_month"] += 1

    sites: List[Dict[str, Any]] = []
    for s in by_site.values():
        avg = round(s["_score_sum"] / s["_score_n"] * 100) if s["_score_n"] else None
        sites.append(
            {
                "site": s["site"],
                "this_month": s["this_month"],
                "prev_month": s["prev_month"],
                "total": s["total"],
                "avg_score_pct": avg,
                "breakeven": BREAKEVEN_STUDENTS_PER_MONTH,
                "on_track": s["this_month"] >= BREAKEVEN_STUDENTS_PER_MONTH,
            }
        )
    sites.sort(key=lambda x: (-x["this_month"], -x["total"], x["site"]))

    return {
        "generated_at": now.isoformat(),
        "current_month": f"{cur[0]:04d}-{cur[1]:02d}",
        "prev_month": f"{prev[0]:04d}-{prev[1]:02d}",
        "breakeven": BREAKEVEN_STUDENTS_PER_MONTH,
        "sites": sites,
        "has_data": bool(rows),
    }
