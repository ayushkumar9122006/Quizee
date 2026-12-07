"""Content-Security-Policy reports from browsers.

The website sends the policy in "Report-Only" mode first: nothing is blocked, but when a page loads
something the policy would block, the browser POSTs a short JSON report here. Each report is written
to the server log as one line, so the owner can check the Render log before switching the policy on.

No login (browsers send these on their own). Bodies over 8 KB are ignored, and at most
100 lines are logged per 10 minutes so the log cannot be flooded.
"""
import json
import logging
import time

from fastapi import APIRouter, Request, Response

router = APIRouter(tags=["CSP"])
log = logging.getLogger("quizee.csp")

MAX_BODY = 8 * 1024
WINDOW_SEC = 600
MAX_PER_WINDOW = 100
_window = {"start": 0.0, "count": 0}


def _allowed(now: float) -> bool:
    if now - _window["start"] > WINDOW_SEC:
        _window["start"], _window["count"] = now, 0
    _window["count"] += 1
    return _window["count"] <= MAX_PER_WINDOW


def summarize(body: bytes) -> str | None:
    """One short line from a report (old "csp-report" format or the newer Reporting API list)."""
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return None
    items = data if isinstance(data, list) else [data]
    lines = []
    for item in items[:5]:
        if not isinstance(item, dict):
            continue
        r = item.get("csp-report") or item.get("body") or item
        if not isinstance(r, dict):
            continue
        directive = r.get("violated-directive") or r.get("effectiveDirective") or r.get("effective-directive") or "?"
        blocked = r.get("blocked-uri") or r.get("blockedURL") or "?"
        page = r.get("document-uri") or r.get("documentURL") or "?"
        if directive == "?" and blocked == "?":
            continue                                    # not a real report
        lines.append(f"{directive} blocked={str(blocked)[:150]} page={str(page)[:150]}")
    return " | ".join(lines) or None


@router.post("/csp-report", status_code=204, include_in_schema=False)
async def csp_report(request: Request) -> Response:
    body = await request.body()
    if len(body) <= MAX_BODY and _allowed(time.time()):
        line = summarize(body)
        if line:
            log.warning("CSP report: %s", line)
    return Response(status_code=204)
