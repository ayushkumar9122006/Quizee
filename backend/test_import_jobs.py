"""Bulk Import "Extract" as a background job: POST /quizzes/import/analyze-pdf/start + GET /quizzes/import/jobs/{id}.

Checks: the job gives the same questions as the old one-request endpoint; errors (not a PDF, scanned PDF)
come back like before; only the admin who sent the PDF can read the job; one running PDF per admin.

Run:  python test_import_jobs.py   (no database needed)
"""
import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import httpx  # noqa: E402
import pymupdf  # noqa: E402

from models.all_models import User, UserRole  # noqa: E402
from services import import_jobs  # noqa: E402

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "pdf-format", "sample_jee_main.pdf")


def blank_pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    return doc.tobytes()


async def poll(c, job_id, limit=120):
    t0 = time.time()
    while time.time() - t0 < limit:
        r = await c.get(f"/quizzes/import/jobs/{job_id}")
        if r.status_code != 200 or r.json()["status"] != "running":
            return r
        assert isinstance(r.json()["elapsed_sec"], int)
        await asyncio.sleep(0.2)
    raise AssertionError("job did not finish")


async def main():
    import main as app_main
    from utils.dependencies import get_current_user
    admin1 = User(id="admin-1", name="A1", email="a1@x.com", role=UserRole.admin)
    admin2 = User(id="admin-2", name="A2", email="a2@x.com", role=UserRole.admin)
    student = User(id="stu-1", name="S", email="s@x.com", role=UserRole.student)
    current = {"u": admin1}
    app_main.app.dependency_overrides[get_current_user] = lambda: current["u"]
    pdf = open(SAMPLE, "rb").read()
    form = {"default_pos_marks": "4", "default_neg_marks": "1", "default_section": "Physics – Section A"}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_main.app), base_url="http://t", timeout=120) as c:
        # 1. same result as the old endpoint
        old = await c.post("/quizzes/import/analyze-pdf", files={"file": ("p.pdf", pdf, "application/pdf")}, data=form)
        assert old.status_code == 200, old.text
        r = await c.post("/quizzes/import/analyze-pdf/start", files={"file": ("p.pdf", pdf, "application/pdf")}, data=form)
        assert r.status_code == 200 and r.json()["job_id"], r.text
        job_id = r.json()["job_id"]
        # 2. another admin / a student cannot read it
        current["u"] = admin2
        assert (await c.get(f"/quizzes/import/jobs/{job_id}")).status_code == 404
        current["u"] = student
        assert (await c.get(f"/quizzes/import/jobs/{job_id}")).status_code == 403
        current["u"] = admin1
        done = await poll(c, job_id)
        assert done.status_code == 200 and done.json()["status"] == "done", done.text
        res = done.json()["result"]
        assert res["total_questions"] == old.json()["total_questions"] > 0, (res["total_questions"], old.json()["total_questions"])
        assert [q.get("statement") or q.get("text") for q in res["questions"]] == \
               [q.get("statement") or q.get("text") for q in old.json()["questions"]]
        # a lost reply can be asked for again
        again = await c.get(f"/quizzes/import/jobs/{job_id}")
        assert again.status_code == 200 and again.json()["result"]["total_questions"] == res["total_questions"]
        print(f"✓ 1-2. job gives the same {res['total_questions']} questions as the old endpoint; owner only; repeatable")

        # 3. errors come back like before
        r = await c.post("/quizzes/import/analyze-pdf/start", files={"file": ("p.txt", b"hello", "text/plain")}, data=form)
        assert r.status_code == 400, r.text
        r = await c.post("/quizzes/import/analyze-pdf/start", files={"file": ("scan.pdf", blank_pdf(), "application/pdf")}, data=form)
        assert r.status_code == 200, r.text
        bad = await poll(c, r.json()["job_id"])
        old_bad = await c.post("/quizzes/import/analyze-pdf", files={"file": ("scan.pdf", blank_pdf(), "application/pdf")}, data=form)
        assert bad.status_code == 422 == old_bad.status_code and bad.json()["detail"] == old_bad.json()["detail"], (bad.text, old_bad.text)
        assert (await c.get("/quizzes/import/jobs/nope")).status_code == 404
        print("✓ 3. not a PDF → 400; scanned PDF → same 422 message as before; unknown job → 404")

        # 4. one running PDF per admin, at most MAX_RUNNING on the server
        slow = import_jobs.start("admin-1", lambda: (time.sleep(0.6), {"ok": 1})[1])
        r = await c.post("/quizzes/import/analyze-pdf/start", files={"file": ("p.pdf", pdf, "application/pdf")}, data=form)
        assert r.status_code == 409, r.text
        other = import_jobs.start("admin-3", lambda: (time.sleep(0.6), {"ok": 2})[1])
        current["u"] = admin2
        r = await c.post("/quizzes/import/analyze-pdf/start", files={"file": ("p.pdf", pdf, "application/pdf")}, data=form)
        assert r.status_code == 429, r.text
        current["u"] = admin1
        while import_jobs.running_count():
            await asyncio.sleep(0.05)
        assert import_jobs.get(slow, "admin-1")["result"] == {"ok": 1} and import_jobs.get(other, "admin-3")["status"] == "done"
        # a new import replaces the admin's finished jobs
        r = await c.post("/quizzes/import/analyze-pdf/start", files={"file": ("p.pdf", pdf, "application/pdf")}, data=form)
        assert r.status_code == 200 and import_jobs.get(slow, "admin-1") is None and import_jobs.get(job_id, "admin-1") is None
        assert (await poll(c, r.json()["job_id"])).json()["status"] == "done"
        print("✓ 4. second PDF while one is read → 409; server full → 429; finished jobs replaced by a new import")

    print("test_import_jobs PASSED")


if __name__ == "__main__":
    asyncio.run(main())
