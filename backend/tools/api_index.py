"""Print the complete endpoint list (Markdown) from the code, for docs/API.md.

    cd backend && python tools/api_index.py > /tmp/endpoints.md

Auth comes from each route's dependencies: Admin (require_admin), Student (require_student),
Login (any signed-in user), None.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SECRET_KEY", "docs-only-not-a-real-key-0123456789abcdef")

import main  # noqa: E402,F401  (registers every router)
from fastapi.routing import APIRoute  # noqa: E402
import routers  # noqa: E402


def _calls(dep, seen=None):
    seen = set() if seen is None else seen
    for d in dep.dependencies:
        name = getattr(d.call, "__name__", "")
        if name not in seen:
            seen.add(name)
            _calls(d, seen)
    return seen


def auth_of(route: APIRoute) -> str:
    names = _calls(route.dependant)
    if "require_admin" in names:
        return "Admin"
    if "require_student" in names:
        return "Student"
    if "get_current_user" in names:
        return "Login"
    return "None"


def main_() -> None:
    rows = []
    for mod_name in sorted(m for m in dir(routers) if not m.startswith("_")):
        router = getattr(getattr(routers, mod_name), "router", None)
        if router is None:
            continue
        for r in router.routes:
            if not isinstance(r, APIRoute):
                continue
            for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
                doc = (r.description or r.endpoint.__doc__ or r.name.replace("_", " ")).strip().splitlines()[0]
                rows.append((r.path, m, auth_of(r), doc.strip().rstrip(".")[:110], mod_name))
    rows.sort(key=lambda x: (x[4], x[0], x[1]))
    print("| Method | Endpoint | Auth | What it does |")
    print("|---|---|---|---|")
    print("| GET | `/health` | None | Status, version, AI settings |")
    for path, m, auth, doc, _ in rows:
        print(f"| {m} | `{path}` | {auth} | {doc.replace('|', '/')} |")


if __name__ == "__main__":
    main_()
