"""
Image-only questions (whole statement is a picture, no text layer): the AI looks at several
pictures in ONE request (free OpenRouter models allow ~50 requests a day) and returns a
chapter number per picture. The admin's own model (OPENROUTER_MODEL) is tried first, a
failing model falls through to the next, 429 is retried, and the reason is reported when
nothing works. Simulated OpenRouter (no network). Run: python test_image_chapter_tagging.py
"""
import asyncio
import httpx
import services.chapter_tagger as T
from database.config import settings

calls = []


def chapters_numbered(prompt, names):
    nums = []
    for name in names:
        for line in prompt.splitlines():
            if name in line and line.strip()[:1].isdigit():
                nums.append(line.strip().split(".")[0])
                break
    return nums


async def fake(messages, max_tokens=1000, model=None, temperature=None, timeout=30):
    content = messages[-1]["content"]
    assert isinstance(content, list)
    pics = [c for c in content if c["type"] == "image_url"]
    calls.append((model, len(pics)))
    if model == "my/own-model:free" and len(pics) == 5 and calls.count(("my/own-model:free", 5)) == 1:
        req = httpx.Request("POST", "https://openrouter.ai")      # first try: too many requests
        raise httpx.HTTPStatusError("429", request=req, response=httpx.Response(429, request=req, headers={"retry-after": "0"}))
    if model == "my/own-model:free" and len(pics) == 2:
        raise RuntimeError("model is down")                       # falls through to the next model
    nums = chapters_numbered(content[0]["text"], ["Kinematics", "Laws of Motion"])
    return "\n".join(f"{i + 1}: {nums[i % 2]}" for i in range(len(pics)))


async def main():
    real_sleep = asyncio.sleep
    T.asyncio.sleep = lambda s: real_sleep(0)          # don't really wait on 429
    settings.openrouter_api_key = "test-key"
    settings.openrouter_model = "my/own-model:free"
    T.call_openrouter = fake
    img = "data:image/png;base64,iVBORw0KGgo="
    items = [{"key": str(i), "text": "", "subject": "Physics", "image": img} for i in range(7)]
    items.append({"key": "no-pic", "text": "", "subject": "Physics"})
    res = {r["key"]: r for r in await T.suggest_many(items)}

    # 7 pictures → 2 batches (5 + 2); first call 429 then retried, then own model down → next model
    assert sorted(calls) == sorted([("my/own-model:free", 5), ("my/own-model:free", 5),     # 429 → retried
                                    ("my/own-model:free", 2), ("google/gemma-3-27b-it:free", 2)]), calls
    assert "Kinematic" in res["0"]["chapter"] and res["1"]["chapter"] == "Laws of Motion", res
    assert all(res[str(i)]["chapter"] and res[str(i)]["source"] == "ai" and not res[str(i)]["read_error"] for i in range(7))
    assert res["no-pic"]["chapter"] is None and not res["no-pic"]["read_error"]

    # every model failing → the reason is reported (shown on the review screen)
    async def all_fail(messages, **kw):
        raise RuntimeError("No endpoints found matching your data policy")
    T.call_openrouter = all_fail
    T._vision_working = None
    [r] = await T.suggest_many([{"key": "x", "text": "", "subject": "Physics", "image": img}])
    assert r["chapter"] is None and "data policy" in (r["read_error"] or ""), r
    assert T.vision_status()["vision_last_error"]

    # without an AI key nothing is sent and the reason says so
    settings.openrouter_api_key = ""
    calls.clear()
    T.call_openrouter = fake
    [r] = await T.suggest_many([{"key": "y", "text": "", "subject": "Physics", "image": img}])
    assert r["chapter"] is None and not calls and "OPENROUTER_API_KEY" in r["read_error"], r
    print("test_image_chapter_tagging PASSED")


asyncio.run(main())
