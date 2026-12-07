"""POST /csp-report: browser CSP reports are logged as one short line, never fail, and cannot flood the log.

Run:  python test_csp_report.py   (no database needed)
"""
import asyncio
import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import httpx  # noqa: E402

import routers.csp_report as cr  # noqa: E402


class Grab(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


async def main():
    from main import app
    grab = Grab()
    cr.log.addHandler(grab)
    old = {"csp-report": {"document-uri": "https://quizee-family.vercel.app/", "violated-directive": "script-src-elem",
                          "blocked-uri": "https://evil.example/x.js"}}
    new = [{"type": "csp-violation", "body": {"documentURL": "https://quizee-family.vercel.app/home",
                                              "effectiveDirective": "img-src", "blockedURL": "http://insecure.example/a.png"}}]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.post("/csp-report", content=json.dumps(old), headers={"Content-Type": "application/csp-report"})
        assert r.status_code == 204, r.text
        assert grab.lines[-1].startswith("CSP report: script-src-elem blocked=https://evil.example/x.js"), grab.lines
        print("✓ 1. old-style report logged as one line")

        r = await c.post("/csp-report", content=json.dumps(new), headers={"Content-Type": "application/reports+json"})
        assert r.status_code == 204 and "img-src blocked=http://insecure.example/a.png" in grab.lines[-1]
        print("✓ 2. Reporting-API report logged")

        n = len(grab.lines)
        for body in (b"not json", b"[1, 2]", b"{}", b"x" * (cr.MAX_BODY + 1)):
            r = await c.post("/csp-report", content=body)
            assert r.status_code == 204
        assert len(grab.lines) == n
        print("✓ 3. junk, empty and oversized bodies → 204, nothing logged")

        cr._window.update(start=0.0, count=0)
        for _ in range(cr.MAX_PER_WINDOW + 20):
            await c.post("/csp-report", content=json.dumps(old))
        logged = len(grab.lines) - n
        assert logged == cr.MAX_PER_WINDOW, logged
        print(f"✓ 4. flood of {cr.MAX_PER_WINDOW + 20} reports → only {cr.MAX_PER_WINDOW} logged")

        r = await c.get("/openapi.json")
        assert "/csp-report" not in r.json()["paths"]
        print("✓ 5. not listed in the API docs")
    print("\n🎉 ALL CSP REPORT TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
