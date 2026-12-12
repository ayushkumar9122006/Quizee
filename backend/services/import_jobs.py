"""
"Extract Questions" (Bulk Import PDF) as a background job.

Reading a big paper can take several minutes on the small Render plan (0.1 CPU), longer than a
browser will wait for one request. So the upload returns a job id at once, the PDF is read in a
worker thread, and the admin's page asks GET /quizzes/import/jobs/{id} every few seconds.

Jobs live in this process's memory (the API runs as one process). If the server restarts, the job
is gone and the page says so ("press Extract again"). Finished jobs are kept 15 minutes, so a poll
whose reply was lost on a bad connection can ask again.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Callable, Optional

from fastapi import HTTPException

KEEP_FINISHED_SEC = 15 * 60
MAX_RUNNING = 2            # the small server reads at most two PDFs at a time

_jobs: dict[str, dict] = {}


def _prune(now: float) -> None:
    for jid in [j for j, job in _jobs.items() if job["finished"] and now - job["finished"] > KEEP_FINISHED_SEC]:
        _jobs.pop(jid, None)


def running_count() -> int:
    return sum(1 for job in _jobs.values() if job["status"] == "running")


def running_for(owner_id: str) -> Optional[str]:
    return next((jid for jid, job in _jobs.items() if job["owner"] == owner_id and job["status"] == "running"), None)


def start(owner_id: str, work: Callable[[], Any]) -> str:
    """Run work() (blocking) in a worker thread; returns the job id. Must be called inside the event loop."""
    now = time.time()
    _prune(now)
    # a new import replaces this admin's finished ones (their results can be large)
    for jid in [j for j, job in _jobs.items() if job["owner"] == owner_id and job["status"] != "running"]:
        _jobs.pop(jid, None)
    job_id = uuid.uuid4().hex
    job = {"owner": owner_id, "status": "running", "started": now, "finished": None,
           "result": None, "error": None, "code": None}

    async def runner():
        try:
            job["result"] = await asyncio.to_thread(work)
            job["status"] = "done"
        except HTTPException as e:
            job["status"], job["error"], job["code"] = "error", e.detail, e.status_code
        except Exception as e:  # noqa: BLE001 — shown to the admin like the old endpoint did
            job["status"], job["error"], job["code"] = "error", f"Failed to analyze PDF: {e}", 500
        finally:
            job["finished"] = time.time()

    job["task"] = asyncio.get_running_loop().create_task(runner())   # keep a reference until it ends
    _jobs[job_id] = job
    return job_id


def get(job_id: str, owner_id: str) -> Optional[dict]:
    _prune(time.time())
    job = _jobs.get(job_id)
    if job is None or job["owner"] != owner_id:
        return None
    return job


def elapsed(job: dict) -> int:
    return int((job["finished"] or time.time()) - job["started"])
