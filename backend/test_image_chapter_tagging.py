"""
Image-only questions (whole statement is a picture, no text layer): the tagger asks a
vision model to read the picture first, then tags the chapter from that text, and
returns the text (read_text) so it can be saved as tag_text.
Uses a simulated OpenRouter (no network). Run: python test_image_chapter_tagging.py
"""
import asyncio
import services.chapter_tagger as T
from database.config import settings

READ = "The velocity of a particle is v = -x i + 2y j - z k m/s. The magnitude of acceleration at point (1,2,4) is"
calls = {"vision": [], "text": 0}


async def fake_openrouter(messages, max_tokens=1000, model=None, temperature=None, timeout=30):
    content = messages[-1]["content"]
    if isinstance(content, list):                    # vision request
        calls["vision"].append(model)
        if model == "google/gemma-3-27b-it:free":   # first free model "is down"
            raise RuntimeError("404 no endpoints")
        assert content[1]["image_url"]["url"].startswith("data:image/")
        return READ
    calls["text"] += 1
    # answer with the number of the Kinematics chapter in the numbered list
    for line in content.splitlines():
        if "Kinematics" in line and line.strip()[:1].isdigit():
            return line.strip().split(".")[0]
    return "1"


async def main():
    settings.openrouter_api_key = "test-key"
    T.call_openrouter = fake_openrouter
    img = "data:image/png;base64,iVBORw0KGgo="
    res = await T.suggest_many([
        {"key": "1", "text": "", "subject": "Physics", "image": img},
        {"key": "2", "text": "", "subject": "Physics"},                     # no text, no picture
    ])
    r1, r2 = res
    assert r1["read_text"] == READ, r1
    assert r1["chapter"] and "Kinematic" in r1["chapter"], r1
    assert calls["vision"][:2] == ["google/gemma-3-27b-it:free", "qwen/qwen2.5-vl-72b-instruct:free"], calls
    assert T._vision_working == "qwen/qwen2.5-vl-72b-instruct:free"
    assert r2["chapter"] is None and r2["read_text"] is None and r2["read_error"] is None, r2
    assert r1["read_error"] is None, r1

    # the working model is remembered: next picture goes straight to it
    calls["vision"].clear()
    await T.suggest_many([{"key": "3", "text": "", "subject": "Physics", "image": img}])
    assert calls["vision"] == ["qwen/qwen2.5-vl-72b-instruct:free"], calls

    # every model failing → the reason is reported (shown on the review screen)
    async def all_fail(messages, max_tokens=1000, model=None, temperature=None, timeout=30):
        if isinstance(messages[-1]["content"], list):
            raise RuntimeError("No endpoints found matching your data policy")
        return "1"
    T.call_openrouter = all_fail
    [r] = await T.suggest_many([{"key": "5", "text": "", "subject": "Physics", "image": img}])
    assert r["chapter"] is None and "data policy" in (r["read_error"] or ""), r
    assert T.vision_status()["vision_last_error"]

    # without an AI key nothing is sent and the reason says so
    T.call_openrouter = fake_openrouter
    settings.openrouter_api_key = ""
    calls["vision"].clear()
    [r] = await T.suggest_many([{"key": "4", "text": "", "subject": "Physics", "image": img}])
    assert r["chapter"] is None and not calls["vision"]
    assert "OPENROUTER_API_KEY" in r["read_error"], r
    print("test_image_chapter_tagging PASSED")


asyncio.run(main())
