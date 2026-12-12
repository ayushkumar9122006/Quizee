"""'Chapters not studied yet' on My Progress (progress_service._not_studied), updated test by test."""
import os
os.environ.setdefault("SECRET_KEY", "x-local-only-0123456789abcdef0123")
from datetime import datetime

from services import progress_service as ps


class FakeCohorts:
    def quiz_title(self, qid):
        return f"Test {qid}"


def pq(subject, chapter, kind, reason=None, mx=4.0, marks=None):
    if marks is None:
        marks = mx if kind == "correct" else (-1.0 if kind == "wrong" else 0.0)
    return {"subject": subject, "chapter": chapter, "kind": kind, "reason": reason, "max": mx, "marks": marks}


def test(n, rows):
    return {"quiz_id": str(n), "attempt_id": f"a{n}", "date": datetime(2026, 12, n), "per_question": rows}


c = FakeCohorts()
mine = [
    test(1, [pq("Physics", "Optics", "skipped", "not_studied"), pq("Physics", "Optics", "wrong", "not_studied"),
             pq("Chemistry", "Mole Concept", "skipped", "not_studied"), pq("Mathematics", "Matrices", "wrong", "not_studied"),
             pq("Physics", "Kinematics", "wrong", "calculation"), pq("Physics", "Untagged", "skipped", "not_studied")]),
    # Optics: only an untagged skip → still not studied; Matrices: right answer → studied now
    test(2, [pq("Physics", "Optics", "skipped"), pq("Mathematics", "Matrices", "correct"),
             pq("Chemistry", "Mole Concept", "wrong", "not_studied")]),
    # Mole Concept: another reason → studied now
    test(3, [pq("Chemistry", "Mole Concept", "wrong", "formula")]),
]
r = ps._not_studied(c, mine)
names = [(x["subject"], x["chapter"]) for x in r["chapters"]]
assert names == [("Physics", "Optics")], names
opt = r["chapters"][0]
assert opt["questions"] == 2 and opt["marks_lost"] == 9.0 and opt["quiz_title"] == "Test 1" and opt["times_marked"] == 1, opt
done = [(x["chapter"], x["quiz_title"]) for x in r["studied_now"]]
assert done == [("Mole Concept", "Test 3"), ("Matrices", "Test 2")], done
mole = r["studied_now"][0]
assert mole["since"] == datetime(2026, 12, 1), mole

# marked again in a later test → back on the list, counted twice
mine.append(test(4, [pq("Mathematics", "Matrices", "skipped", "not_studied")]))
r = ps._not_studied(c, mine)
assert [x["chapter"] for x in r["chapters"]] == ["Optics", "Matrices"], r["chapters"]
mat = r["chapters"][1]
assert mat["times_marked"] == 1 and mat["quiz_title"] == "Test 4", mat
assert [x["chapter"] for x in r["studied_now"]] == ["Mole Concept"]

# repeated marking keeps the first date and counts tests
mine.append(test(5, [pq("Mathematics", "Matrices", "wrong", "not_studied")]))
mat = ps._not_studied(c, mine)["chapters"][1]
assert mat["times_marked"] == 2 and mat["first_date"] == datetime(2026, 12, 4), mat

assert ps._not_studied(c, []) == {"chapters": [], "studied_now": []}
print("test_not_studied PASSED")
