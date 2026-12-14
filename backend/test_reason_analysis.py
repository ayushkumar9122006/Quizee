"""Reason analysis on My Progress (progress_service._reason_summary): groups, change over time, insights."""
import os
os.environ.setdefault("SECRET_KEY", "x-local-only-0123456789abcdef0123")
from datetime import datetime

from services import progress_service as ps


class FakeCohorts:
    def quiz_title(self, qid):
        return f"Test {qid}"


def pq(subject, chapter, kind, reason=None, mx=4.0):
    marks = 0.0 if kind == "skipped" else (-1.0 if kind == "wrong" else mx)
    return {"subject": subject, "chapter": chapter, "kind": kind, "reason": reason, "max": mx, "marks": marks}


def test(n, rows):
    return {"quiz_id": str(n), "attempt_id": f"a{n}", "date": datetime(2026, 12, n), "per_question": rows}


# Tests 1-3: lots of calculation mistakes (5 marks each); tests 4-6: only one per test, and time trouble every test.
mine = []
for n in range(1, 4):
    mine.append(test(n, [pq("Mathematics", "Integration", "wrong", "calculation"),
                         pq("Mathematics", "Matrices", "wrong", "calculation"),
                         pq("Physics", "Optics", "skipped", "time"),
                         pq("Chemistry", "Mole Concept", "correct")]))
mine.append(test(7, [pq("Physics", "Optics", "skipped")]))  # nothing tagged: not counted as a good test
for n in range(4, 7):
    mine.append(test(n + 4, [pq("Mathematics", "Integration", "wrong", "calculation"),
                             pq("Physics", "Optics", "skipped", "time"),
                             pq("Physics", "Waves", "skipped", "time"),
                             pq("Chemistry", "Bonding", "skipped", "not_studied")]))

r = ps._reason_summary(mine, FakeCohorts())
assert r["tagged_tests"] == 6 and r["tagged"] == 3 * 3 + 3 * 4 and r["untagged"] == 1, (r["tagged_tests"], r["tagged"], r["untagged"])
rows = {x["reason"]: x for x in r["rows"]}
calc = rows["calculation"]
assert calc["questions"] == 9 and calc["marks_lost"] == 45.0 and calc["group"] == "careless", calc
assert calc["top_chapters"][0] == {"subject": "Mathematics", "chapter": "Integration", "questions": 6}, calc["top_chapters"]
assert calc["change"] == {"earlier_per_test": 10.0, "recent_per_test": 5.0, "earlier_tests": 3, "recent_tests": 3, "label": "better"}, calc["change"]
assert rows["time"]["change"]["label"] == "worse" and rows["time"]["subject_marks"] == {"Physics": 36.0}
g = {x["key"]: x for x in r["groups"]}
assert g["careless"]["marks_lost"] == 45.0 and g["careless"]["change"]["label"] == "better"
assert g["pressure"]["marks_lost"] == 36.0 and g["knowledge"]["marks_lost"] == 12.0
assert abs(sum(x["share_pct"] for x in r["groups"]) - 100) < 0.5
assert len(r["per_test"]) == 7 and r["per_test"][3]["tagged"] == 0 and r["per_test"][0]["groups"]["careless"] == 10.0
assert r["per_test"][0]["quiz_title"] == "Test 1"
kinds = [i["kind"] for i in r["insights"]]
assert "main_group" in kinds and "better" in kinds and "worse" in kinds and "repeat" in kinds, r["insights"]
assert any(i["kind"] == "repeat" and i["reason"] == "calculation" for i in r["insights"])
assert any("Silly mistakes: down from 10 to 5 marks" in i["text"] for i in r["insights"]), r["insights"]

# few tests: no change worked out, still totals
r2 = ps._reason_summary(mine[:2], FakeCohorts())
assert r2["rows"][0]["change"] is None and r2["groups"][0]["change"] is None and r2["tagged_tests"] == 2

# coverage hint when the latest test is mostly untagged
r3 = ps._reason_summary([test(1, [pq("Physics", "Optics", "wrong")] * 4 + [pq("Physics", "Optics", "wrong", "misread")])])
assert any(i["kind"] == "coverage" for i in r3["insights"]), r3["insights"]

assert ps._reason_summary([])["rows"] == [] and ps._reason_summary([])["insights"] == []
print("test_reason_analysis PASSED")
