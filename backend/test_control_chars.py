"""PDF text with control characters (NUL from maths fonts) must not reach the database.

Postgres rejects NUL (0x00) in text, which made "Import 75 questions" fail with a 500.
"""
from schemas.quiz import QuizCreate, BulkImportQuestionItem

bad = "If for 3 ≤ r ≤ 30, \x00³⁰ \x01 + 3\x00"

q = QuizCreate(title="T test", questions=[{
    "text": bad, "tag_text": bad, "options": [{"order_index": 0, "text": "a\x00b"}],
}])
qq = q.questions[0]
assert "\x00" not in qq.text and "\x01" not in qq.tag_text, qq.tag_text
assert qq.tag_text == "If for 3 ≤ r ≤ 30, ³⁰  + 3", repr(qq.tag_text)
assert qq.options[0].text == "ab"

b = BulkImportQuestionItem(question_number=1, text="x\x00\ny\tz", review_notes=["n\x00"])
assert b.text == "x\ny\tz" and b.review_notes == ["n"]

print("test_control_chars PASSED")
