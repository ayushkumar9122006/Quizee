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


# Vision models tried (in order) to read the text of image-only questions. Free models
# come and go on OpenRouter, so a few are tried and the first that works is remembered.
# OPENROUTER_VISION_MODEL puts your own choice first.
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
_vision_working: Optional[str] = None
_vision_last_error: str = ""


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
_READ_PROMPT = (
    "This image is one question from a JEE (Physics / Chemistry / Mathematics) exam paper. "
    "Copy out the question text and its options as plain text. Write maths simply (x^2, sqrt(x), "
    "integral, theta). Output only the text, nothing else."
)


def _image_ok(image: Optional[str]) -> bool:
    return isinstance(image, str) and (image.startswith("data:image/") or image.startswith("http"))


async def read_image_text(image: str) -> str:
    """Plain text of an image-only question, read by a vision model ("" when not possible)."""
    global _vision_working, _vision_last_error
    if not settings.openrouter_api_key or not _image_ok(image):
        return ""
    errors = []
    models = [m for m in [settings.openrouter_vision_model, _vision_working] if m] + _VISION_MODELS
    seen = set()
    for model in models:
        if model in seen:
            continue
        seen.add(model)
        try:
            out = await call_openrouter(
                [{"role": "user", "content": [
                    {"type": "text", "text": _READ_PROMPT},
                    {"type": "image_url", "image_url": {"url": image}},
                ]}],
                max_tokens=500, model=model, temperature=0, timeout=60,
            )
        except Exception as e:
            errors.append(f"{model} → {_short_error(e)}")
            if model == _vision_working:
                _vision_working = None
            continue
        out = (out or "").strip()
        if len(out) >= 8:
            _vision_working = model
            _vision_last_error = ""
            return out[:4000]
        errors.append(f"{model} → empty answer")
    _vision_last_error = errors[-1] if errors else "no model answered"
    log.warning("Reading a picture question failed with every model: %s", " | ".join(errors))
    return ""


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

    async def one(item: dict) -> dict:
        read_text = None
        read_error = None
        async with sem:
            # image-only question: let a vision model read it first
            if use_ai and len((item.get("text") or "").strip()) < 8 and _image_ok(item.get("image")):
                if not settings.openrouter_api_key:
                    read_error = "OPENROUTER_API_KEY is not set on the server"
                else:
                    read_text = await read_image_text(item["image"]) or None
                    if read_text:
                        item["text"] = read_text
                    else:
                        read_error = _vision_last_error or "the AI could not read the picture"
            res = await suggest_chapter(item.get("text", ""), item.get("subject"), use_ai=use_ai)
        return {"key": item.get("key"), **res, "read_text": read_text, "read_error": read_error}

    results = list(await asyncio.gather(*(one(i) for i in items)))

    # Single-subject papers often carry no subject heading. When most confident
    # suggestions agree on one subject, re-tag the outliers within that subject
    # (e.g. a Chemistry paper where "order" made one question look like Maths).
    unknown = [i for i, it in enumerate(items) if not normalize_subject(it.get("subject"))]
    hits = [results[i]["subject"] for i in unknown if results[i].get("chapter")]
    if len(hits) >= 5:
        top, n = Counter(hits).most_common(1)[0]
        if n / len(hits) >= 0.6:
            redo = [i for i in unknown if results[i].get("subject") != top]

            async def again(i: int) -> None:
                async with sem:
                    res = await suggest_chapter(items[i].get("text", ""), top, use_ai=use_ai)
                results[i] = {"key": items[i].get("key"), **res, "subject": top, "read_text": results[i].get("read_text"), "read_error": results[i].get("read_error")}

            await asyncio.gather(*(again(i) for i in redo))
    return results
