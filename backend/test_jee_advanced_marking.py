"""JEE Advanced multi-correct partial marking: +4 all correct, +3/+2/+1 one per correct option chosen, -2 any wrong, 0 blank."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from types import SimpleNamespace
from crud.session import evaluate_answer


def q(correct, pos=4.0, neg=2.0):
    return SimpleNamespace(question_type="multi_correct", raw_answer=",".join("ABCD"[i] for i in correct), correct_answer=None,
                           positive_marks=pos, negative_marks=neg, marks=pos, options=[])


def score(question, chosen):
    return evaluate_answer(question, None, json.dumps(chosen) if chosen else None)["marks"]


all4, three, two, one = q([0, 1, 2, 3]), q([0, 1, 2]), q([0, 2]), q([3])
cases = [
    (all4, [0, 1, 2, 3], 4), (all4, [0, 1, 2], 3), (all4, [1, 3], 2), (all4, [2], 1),
    (three, [0, 1, 2], 4), (three, [0, 1], 2), (three, [2], 1), (three, [0, 3], -2),
    (two, [0, 2], 4), (two, [0], 1), (two, [1], -2),
    (one, [3], 4), (one, [3, 0], -2),
    (all4, [], 0),
    (q([0, 1], pos=1, neg=0), [0, 2], 0),      # formula test: no negative marking means no minus
]
for question, chosen, want in cases:
    got = score(question, chosen)
    assert got == want, (question.raw_answer, chosen, got, want)
print("test_jee_advanced_marking PASSED")
