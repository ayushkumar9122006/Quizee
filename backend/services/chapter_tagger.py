"""
Chapter tagging — suggests a JEE syllabus chapter for a question.

Strategy
  1. If an OpenRouter key is configured, ask the LLM to choose ONE chapter
     from the fixed syllabus list (by number, so it can't invent names).
  2. Otherwise — or if the AI call fails / returns garbage — fall back to the
     keyword matcher in jee_syllabus.

Suggestions are never treated as final: they're saved with
chapter_source = "ai" | "keyword" and the admin confirms them in the
tagging / review screens (which stores chapter_source = "admin").
"""
from __future__ import annotations

import asyncio
import logging
import re
from collections import Counter
from typing import Optional

from database.config import settings
from services.jee_syllabus import SYLLABUS, SUBJECTS, keyword_scores, keyword_suggest, normalize_subject
from utils.openrouter import call_openrouter

log = logging.getLogger("chapter_tagger")

_MAX_CONCURRENCY = 4
_MAX_TEXT = 1500
_TOPICS_PER_CHAPTER = 7


def _numbered_chapters(subject: Optional[str]) -> list[tuple[str, str]]:
    subjects = [subject] if subject in SYLLABUS else SUBJECTS
    return [(subj, ch) for subj in subjects for ch, _ in SYLLABUS[subj]]


def _topics(subj: str, chapter: str) -> str:
    """A few typical topics so the model knows what each chapter covers (names alone are ambiguous)."""
    for ch, kws in SYLLABUS[subj]:
        if ch == chapter:
            picked = [k for k in kws if len(k) > 3 and not k.startswith("∫")][:_TOPICS_PER_CHAPTER]
            return ", ".join(picked)
    return ""


async def _ask(prompt: str, max_tokens: int = 12) -> str:
    return await call_openrouter(
        [{"role": "system", "content": "You are an expert JEE (Physics, Chemistry, Mathematics) teacher who classifies questions by NCERT / JEE Main syllabus chapter. Answer with numbers only."},
         {"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        model=settings.openrouter_tag_model or None,
        temperature=0,
    )


async def _ai_suggest(text: str, subject: Optional[str]) -> Optional[tuple[str, str]]:
    choices = _numbered_chapters(subject)
    listing = "\n".join(
        (f"{i + 1}. {ch}" if subject in SYLLABUS else f"{i + 1}. {subj}: {ch}") + f"  ({_topics(subj, ch)})"
        for i, (subj, ch) in enumerate(choices)
    )
    prompt = (
        f"{'Subject: ' + subject if subject else 'Subject: not given (Physics, Chemistry or Mathematics)'}\n\n"
        f"Question:\n{text[:_MAX_TEXT]}\n\n"
        f"Chapters (typical topics in brackets):\n{listing}\n\n"
        "Which chapter does this question test? Decide by the concept needed to SOLVE it, not by words that only "
        "appear in the story (e.g. a rod moving in a magnetic field is electromagnetic induction; the maximum of "
        "a sin x + b cos x is trigonometry). Reply with ONLY the chapter number."
    )
    m = re.search(r"\d+", await _ask(prompt) or "")
    if not m:
        return None
    idx = int(m.group(0)) - 1
    return choices[idx] if 0 <= idx < len(choices) else None


async def _ai_pick(text: str, a: tuple[str, str], b: tuple[str, str]) -> Optional[tuple[str, str]]:
    """Second opinion between two candidate chapters (AI vs keywords disagreed)."""
    prompt = (
        f"Question:\n{text[:_MAX_TEXT]}\n\n"
        f"1. {a[0]}: {a[1]}  ({_topics(*a)})\n2. {b[0]}: {b[1]}  ({_topics(*b)})\n\n"
        "Which of these two chapters does the question test (the concept needed to solve it)? Reply 1 or 2 only."
    )
    m = re.search(r"[12]", await _ask(prompt, max_tokens=4) or "")
    if not m:
        return None
    return a if m.group(0) == "1" else b


# Vision models tried (in order) for image-only questions. Your own models come first
# (OPENROUTER_VISION_MODEL, OPENROUTER_TAG_MODEL, OPENROUTER_MODEL); free models come and go
# on OpenRouter, so a few more are tried and the first that works is remembered.
_VISION_MODELS = [
    "google/gemma-3-27b-it:free",
    "qwen/qwen2.5-vl-72b-instruct:free",
    "meta-llama/llama-3.2-11b-vision-instruct:free",
    "mistralai/mistral-small-3.1-24b-instruct:free",
    "google/gemma-3-12b-it:free",
    "google/gemini-2.0-flash-exp:free",
    "google/gemini-2.0-flash-001",
    "openai/gpt-4o-mini",
]
_PICS_PER_CALL = 5      # several pictures per request: free models allow only ~50 requests a day
_vision_working: Optional[str] = None
_vision_last_error: str = ""


def _image_ok(image: Optional[str]) -> bool:
    return isinstance(image, str) and (image.startswith("data:image/") or image.startswith("http"))


def _short_error(e: Exception) -> str:
    resp = getattr(e, "response", None)
    if resp is not None:
        try:
            body = resp.json().get("error", {})
            msg = body.get("message") if isinstance(body, dict) else str(body)
        except Exception:
            msg = (resp.text or "")[:200]
        return f"HTTP {resp.status_code}: {msg}"[:240]
    return (f"{type(e).__name__}: {e}")[:240]


def vision_status() -> dict:
    """For /health: is reading pictures set up, and which model worked last (no secrets)."""
    return {"ai_key_set": bool(settings.openrouter_api_key),
            "vision_model": _vision_working or settings.openrouter_vision_model or None,
            "vision_last_error": _vision_last_error or None}


def _vision_models() -> list[str]:
    out = []
    for m in [settings.openrouter_vision_model, _vision_working, settings.openrouter_tag_model,
              settings.openrouter_model, *_VISION_MODELS]:
        if m and m not in out:
            out.append(m)
    return out


async def _call_with_retry(messages: list, model: str, max_tokens: int) -> str:
    """One model; waits and retries when OpenRouter says 'too many requests' (429)."""
    for attempt in range(3):
        try:
            return await call_openrouter(messages, max_tokens=max_tokens, model=model, temperature=0, timeout=90)
        except Exception as e:
            resp = getattr(e, "response", None)
            if resp is not None and resp.status_code == 429 and attempt < 2:
                try:
                    wait = float(resp.headers.get("retry-after") or 0)
                except ValueError:
                    wait = 0
                await asyncio.sleep(min(max(wait, 8 * (attempt + 1)), 30))
                continue
            raise
    return ""


async def _tag_picture_batch(batch: list[dict], subject: Optional[str]) -> dict:
    """batch: [{key, image}] (same subject) → {key: (subject, chapter)}; one request for all pictures."""
    global _vision_working, _vision_last_error
    choices = _numbered_chapters(subject)
    listing = "\n".join(
        (f"{i + 1}. {ch}" if subject in SYLLABUS else f"{i + 1}. {subj}: {ch}") + f"  ({_topics(subj, ch)})"
        for i, (subj, ch) in enumerate(choices)
    )
    n = len(batch)
    content = [{"type": "text", "text": (
        f"{'Subject: ' + subject if subject else 'Subject: Physics, Chemistry or Mathematics'}\n\n"
        f"Below are {n} pictures, each one question from a JEE exam paper (picture 1 to {n}, in order).\n\n"
        f"Chapters (typical topics in brackets):\n{listing}\n\n"
        "Read each picture and decide which chapter it tests, by the concept needed to SOLVE it. "
        f"Reply with exactly {n} lines, one per picture, in the form 'picture number: chapter number', "
        "e.g. '1: 7'. Nothing else."
    )}]
    for i, it in enumerate(batch):
        content.append({"type": "text", "text": f"Picture {i + 1}:"})
        content.append({"type": "image_url", "image_url": {"url": it["image"]}})
    messages = [{"role": "user", "content": content}]

    errors = []
    for model in _vision_models():
        try:
            out = await _call_with_retry(messages, model, max_tokens=20 + 12 * n)
        except Exception as e:
            errors.append(f"{model}: {_short_error(e)}")
            if model == _vision_working:
                _vision_working = None
            continue
        found = {}
        for a, b in re.findall(r"(\d+)\s*[:.)=\-–]\s*(\d+)", out or ""):
            pi, ci = int(a) - 1, int(b) - 1
            if 0 <= pi < n and 0 <= ci < len(choices):
                found[batch[pi]["key"]] = choices[ci]
        if not found and n == 1:                       # a bare "7" for a single picture
            m = re.search(r"\d+", out or "")
            if m and 0 < int(m.group(0)) <= len(choices):
                found[batch[0]["key"]] = choices[int(m.group(0)) - 1]
        if found:
            _vision_working = model
            _vision_last_error = ""
            return found
        errors.append(f"{model}: answer had no chapter numbers: {(out or '')[:80]!r}")
    # keep every model's reason (the last one is often just "no credits" for a paid fallback)
    _vision_last_error = (" | ".join(errors) if errors else "no model answered")[:2000]
    log.warning("Tagging picture questions failed with every model: %s", " | ".join(errors))
    return {}


async def tag_pictures(items: list[dict]) -> dict:
    """items: [{key, image, subject}] → {key: (subject, chapter)} (missing keys = not tagged)."""
    groups: dict = {}
    for it in items:
        groups.setdefault(normalize_subject(it.get("subject")), []).append(it)
    sem = asyncio.Semaphore(2)
    found: dict = {}

    async def run(batch, subj):
        async with sem:
            found.update(await _tag_picture_batch(batch, subj))

    jobs = [run(group[i:i + _PICS_PER_CALL], subj)
            for subj, group in groups.items() for i in range(0, len(group), _PICS_PER_CALL)]
    await asyncio.gather(*jobs)
    return found


async def suggest_chapter(text: str, subject: Optional[str] = None, use_ai: bool = True) -> dict:
    """
    Returns {"subject", "chapter", "source", "confidence"}; chapter is None when
    nothing sensible could be inferred (e.g. image-only question).

    With AI: the model's choice is checked against the keyword evidence. Agreement → high
    confidence; disagreement → the model gets a second look at just those two chapters.
    Confidence below 0.7 means "please check" in the review screens.
    """
    subject = normalize_subject(subject)
    clean = (text or "").strip()
    if len(clean) < 8:
        return {"subject": subject, "chapter": None, "source": None, "confidence": 0.0}

    ranked = keyword_scores(clean, subject)
    kw = keyword_suggest(clean, subject)

    if use_ai and settings.openrouter_api_key:
        try:
            hit = await _ai_suggest(clean, subject)
            if hit:
                if not kw or (kw[0], kw[1]) == hit:
                    conf = 0.95 if kw else 0.8
                    return {"subject": hit[0], "chapter": hit[1], "source": "ai", "confidence": conf}
                kw_top = (kw[0], kw[1])
                kw_score = ranked[0][0] if ranked else 0
                ai_has_evidence = any((s_, c_) == hit for _, s_, c_ in ranked)
                pick = await _ai_pick(clean, hit, kw_top)
                if pick:
                    # both looks agree on one chapter → trust it; still flag when evidence is thin
                    conf = 0.85 if pick == hit and (ai_has_evidence or kw_score < 3) else 0.7 if pick == hit else 0.75
                    return {"subject": pick[0], "chapter": pick[1], "source": "ai", "confidence": conf}
                return {"subject": hit[0], "chapter": hit[1], "source": "ai", "confidence": 0.6}
        except Exception:
            pass  # fall through to keywords

    if kw:
        return {"subject": kw[0], "chapter": kw[1], "source": "keyword", "confidence": kw[2]}
    return {"subject": subject, "chapter": None, "source": None, "confidence": 0.0}


def question_text_for_tagging(text: Optional[str], options: list | None = None) -> str:
    """Question statement plus option texts — options often carry the decisive keywords."""
    parts = [text or ""]
    for o in options or []:
        t = o.get("text") if isinstance(o, dict) else getattr(o, "text", o if isinstance(o, str) else "")
        if t:
            parts.append(str(t))
    return "\n".join(p for p in parts if p).strip()


async def suggest_many(items: list[dict], use_ai: bool = True) -> list[dict]:
    """items: [{key, text, subject}] → [{key, subject, chapter, source, confidence}]"""
    sem = asyncio.Semaphore(_MAX_CONCURRENCY)

    # Picture-only questions (no text): the AI looks at the pictures, several per request
    pics = [it for it in items
            if use_ai and len((it.get("text") or "").strip()) < 8 and _image_ok(it.get("image"))]
    pic_keys = {id(it) for it in pics}
    pic_tags = await tag_pictures(pics) if (pics and settings.openrouter_api_key) else {}
    pic_error = None if pic_tags else ("OPENROUTER_API_KEY is not set on the server" if not settings.openrouter_api_key
                                       else _vision_last_error or "the AI could not read the pictures")

    async def one(item: dict) -> dict:
        if id(item) in pic_keys:
            hit = pic_tags.get(item.get("key"))
            if hit:
                return {"key": item.get("key"), "subject": hit[0], "chapter": hit[1], "source": "ai",
                        "confidence": 0.75, "read_text": None, "read_error": None}
            return {"key": item.get("key"), "subject": normalize_subject(item.get("subject")), "chapter": None,
                    "source": None, "confidence": 0.0, "read_text": None,
                    "read_error": pic_error or _vision_last_error or "the AI gave no chapter for this picture"}
        async with sem:
            res = await suggest_chapter(item.get("text", ""), item.get("subject"), use_ai=use_ai)
        return {"key": item.get("key"), **res, "read_text": None, "read_error": None}

    results = list(await asyncio.gather(*(one(i) for i in items)))

    # Single-subject papers often carry no subject heading. When most confident
    # suggestions agree on one subject, re-tag the outliers within that subject
    # (e.g. a Chemistry paper where "order" made one question look like Maths).
    unknown = [i for i, it in enumerate(items) if not normalize_subject(it.get("subject"))]
    hits = [results[i]["subject"] for i in unknown if results[i].get("chapter")]
    if len(hits) >= 5:
        top, n = Counter(hits).most_common(1)[0]
        if n / len(hits) >= 0.6:
            redo = [i for i in unknown if results[i].get("subject") != top and id(items[i]) not in pic_keys]

            async def again(i: int) -> None:
                async with sem:
                    res = await suggest_chapter(items[i].get("text", ""), top, use_ai=use_ai)
                results[i] = {"key": items[i].get("key"), **res, "subject": top, "read_text": results[i].get("read_text"), "read_error": results[i].get("read_error")}

            await asyncio.gather(*(again(i) for i in redo))
    return results
