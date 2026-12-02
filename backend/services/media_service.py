"""
Image storage on Cloudinary.

Question / option / diagram images arrive from the editor and the PDF importer as
base64 data URLs. Storing those in Postgres makes every quiz payload huge, so when
Cloudinary is configured they are uploaded and replaced by a CDN URL
(auto-format, auto-quality). Without configuration — or if an upload fails —
the data URL is kept, so saving a quiz never fails because of image storage.

Solution PDFs are NOT uploaded: they must stay behind the "finished the test"
check of GET /quizzes/{id}/solution-pdf.

Uses Cloudinary's signed upload REST API directly (no SDK dependency).
"""
from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Optional
from urllib.parse import urlparse

import httpx

from database.config import settings

_CONCURRENCY = 10


def _credentials() -> Optional[tuple[str, str, str]]:
    """(cloud_name, api_key, api_secret) or None when not configured."""
    if settings.cloudinary_url:
        u = urlparse(settings.cloudinary_url)
        if u.scheme == "cloudinary" and u.hostname and u.username and u.password:
            return u.hostname, u.username, u.password
    if settings.cloudinary_cloud_name and settings.cloudinary_api_key and settings.cloudinary_api_secret:
        return settings.cloudinary_cloud_name, settings.cloudinary_api_key, settings.cloudinary_api_secret
    return None


def is_enabled() -> bool:
    return _credentials() is not None


def sign(params: dict, api_secret: str) -> str:
    """Cloudinary signature: SHA-1 of alphabetically sorted `k=v` pairs joined by `&`, plus the secret."""
    to_sign = "&".join(f"{k}={params[k]}" for k in sorted(params) if params[k] not in (None, ""))
    return hashlib.sha1((to_sign + api_secret).encode("utf-8")).hexdigest()


def _optimised(url: str) -> str:
    # serve WebP/AVIF where supported and an automatic quality level
    return url.replace("/image/upload/", "/image/upload/f_auto,q_auto/", 1) if "/image/upload/" in url else url


async def upload_data_url(data_url: str, folder: Optional[str] = None, client: Optional[httpx.AsyncClient] = None) -> str:
    creds = _credentials()
    if not creds:
        raise RuntimeError("Cloudinary is not configured")
    cloud, key, secret = creds
    params = {"folder": folder or settings.cloudinary_folder, "timestamp": int(time.time())}
    payload = {**params, "api_key": key, "signature": sign(params, secret)}
    url = f"https://api.cloudinary.com/v1_1/{cloud}/image/upload"
    own = client is None
    client = client or httpx.AsyncClient(timeout=60)
    try:
        r = await client.post(url, data=payload, files={"file": (None, data_url)})
        r.raise_for_status()
        return _optimised(r.json()["secure_url"])
    finally:
        if own:
            await client.aclose()


def is_data_image(v) -> bool:
    return isinstance(v, str) and v.startswith("data:image/")


async def externalize_question_images(questions: list, folder: Optional[str] = None) -> int:
    """
    Replace data-URL images on question payloads (pydantic models or ORM objects)
    with Cloudinary URLs, in place. Returns how many images were uploaded.
    """
    if not is_enabled():
        return 0
    targets = []  # (obj, attr)
    for q in questions:
        for attr in ("question_image", "diagram", "explanation_image"):
            if is_data_image(getattr(q, attr, None)):
                targets.append((q, attr))
        for o in getattr(q, "options", None) or []:
            if is_data_image(getattr(o, "image", None)):
                targets.append((o, "image"))
    if not targets:
        return 0
    sem = asyncio.Semaphore(_CONCURRENCY)
    uploaded = 0
    async with httpx.AsyncClient(timeout=45) as client:
        async def one(obj, attr):
            nonlocal uploaded
            async with sem:
                try:
                    setattr(obj, attr, await upload_data_url(getattr(obj, attr), folder, client))
                    uploaded += 1
                except Exception as e:  # keep the data URL — never fail the save
                    print(f"[media] Cloudinary upload failed, keeping inline image: {e}")
        await asyncio.gather(*(one(o, a) for o, a in targets))
    return uploaded


async def move_quiz_images_to_cloudinary(quiz_id: str) -> int:
    """
    Background job, run right after a quiz is saved: replace the quiz's inline
    (base64) images with Cloudinary URLs. The admin doesn't wait for ~200
    uploads; students see the same images either way (inline until moved).
    Images that fail to upload simply stay inline.
    """
    if not is_enabled():
        return 0
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from database.config import AsyncSessionLocal
    from models.all_models import Question
    started = time.time()
    try:
        async with AsyncSessionLocal() as db:
            questions = (await db.execute(
                select(Question).options(selectinload(Question.options)).where(Question.quiz_id == quiz_id)
            )).scalars().all()
            moved = await externalize_question_images(questions)
            if moved:
                await db.commit()
        print(f"[media] Moved {moved} image(s) of quiz {quiz_id[:8]} to Cloudinary in {time.time() - started:.1f}s")
        return moved
    except Exception as e:   # never let a background job crash the server
        print(f"[media] Background image move failed for quiz {quiz_id[:8]}: {e}")
        return 0


# ── Deleting a quiz's images ──────────────────────────────────────────────────

_QUESTION_IMAGE_ATTRS = ("question_image", "diagram", "explanation_image")


def quiz_image_urls(quiz) -> set[str]:
    """All Cloudinary image URLs used by a quiz's questions and options."""
    urls = set()
    for q in quiz.questions or []:
        for attr in _QUESTION_IMAGE_ATTRS:
            v = getattr(q, attr, None)
            if isinstance(v, str) and "res.cloudinary.com/" in v:
                urls.add(v)
        for o in getattr(q, "options", None) or []:
            v = getattr(o, "image", None)
            if isinstance(v, str) and "res.cloudinary.com/" in v:
                urls.add(v)
    return urls


def public_id_from_url(url: str) -> Optional[str]:
    """
    https://res.cloudinary.com/<cloud>/image/upload/f_auto,q_auto/v123/quizee/abc.png → "quizee/abc"
    Returns None for URLs that aren't plain image uploads on our cloud.
    """
    creds = _credentials()
    try:
        p = urlparse(url)
    except Exception:
        return None
    parts = [x for x in p.path.split("/") if x]
    if len(parts) < 4 or parts[1:3] != ["image", "upload"]:
        return None
    if creds and parts[0] != creds[0]:
        return None
    rest = parts[3:]
    # drop transformation segments ("f_auto,q_auto", "w_400") and the version ("v1712345")
    while rest and ("," in rest[0] or (len(rest[0]) > 2 and rest[0][1] == "_" and rest[0][0].isalpha())):
        rest = rest[1:]
    if rest and rest[0].startswith("v") and rest[0][1:].isdigit():
        rest = rest[1:]
    if not rest:
        return None
    last = rest[-1].rsplit(".", 1)[0]
    return "/".join(rest[:-1] + [last])


async def delete_images(urls) -> int:
    """
    Background job after a quiz is deleted: remove its images from Cloudinary.
    Uses the Admin API (100 per call). Failures are only logged.
    """
    creds = _credentials()
    if not creds:
        return 0
    cloud, key, secret = creds
    ids = sorted({pid for pid in (public_id_from_url(u) for u in urls) if pid})
    if not ids:
        return 0
    deleted = 0
    try:
        async with httpx.AsyncClient(timeout=30, auth=(key, secret)) as client:
            for i in range(0, len(ids), 100):
                chunk = ids[i:i + 100]
                r = await client.delete(
                    f"https://api.cloudinary.com/v1_1/{cloud}/resources/image/upload",
                    params=[("public_ids[]", pid) for pid in chunk],
                )
                r.raise_for_status()
                deleted += sum(1 for v in (r.json().get("deleted") or {}).values() if v == "deleted")
        print(f"[media] Deleted {deleted} of {len(ids)} Cloudinary image(s)")
    except Exception as e:
        print(f"[media] Cloudinary delete failed: {e}")
    return deleted
