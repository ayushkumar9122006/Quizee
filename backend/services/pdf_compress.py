"""
Shrink a PDF (solution PDFs are often scans or photos): each picture is re-saved at a lower
resolution as JPEG, one at a time, and unused objects are dropped. Text and vector drawings
are untouched. One picture at a time keeps memory low on the small Render plan.
"""
import gc
import math

import pymupdf


def _trim_memory() -> None:
    try:
        pymupdf.TOOLS.store_shrink(100)
    except Exception:
        pass
    gc.collect()


def compress_pdf(data: bytes, dpi: int = 150, quality: int = 70) -> bytes:
    """Return a smaller copy of the PDF, or the original bytes if that is not smaller."""
    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        done = set()
        for page in doc:
            for info in page.get_images(full=True):
                xref = info[0]
                if xref in done:
                    continue
                done.add(xref)
                try:
                    rects = page.get_image_rects(xref)
                    pix = pymupdf.Pixmap(doc, xref)
                    if pix.alpha or (pix.colorspace and pix.colorspace.n not in (1, 3)):
                        pix = pymupdf.Pixmap(pymupdf.csRGB if (pix.colorspace and pix.colorspace.n >= 3) else pymupdf.csGRAY, pix, 0)
                    shown_in = max((r.width for r in rects), default=page.rect.width) / 72.0   # inches on the page
                    cur_dpi = pix.width / shown_in if shown_in else 0
                    # halve the size while the picture is still sharper than needed
                    steps = int(math.floor(math.log2(cur_dpi / dpi))) if cur_dpi > dpi * 1.4 else 0
                    if steps > 0:
                        pix.shrink(min(steps, 4))
                    jpg = pix.tobytes("jpeg", jpg_quality=quality)
                    old_len = len(doc.xref_stream_raw(xref) or b"")
                    if steps > 0 or len(jpg) < old_len * 0.8:
                        page.replace_image(xref, stream=jpg)
                    pix = None
                except Exception as e:   # odd image types: keep the original
                    print(f"[pdf-compress] kept image {xref}: {e}")
                _trim_memory()
        out = doc.tobytes(garbage=3, deflate=True, clean=False)
    finally:
        doc.close()
        _trim_memory()
    return out if len(out) < len(data) else data


def shrink_to_fit(data: bytes, limit: int) -> bytes:
    """Compress harder until the PDF fits under `limit` bytes (or the last try is returned)."""
    if len(data) <= limit:
        return data
    out = data
    for dpi, quality in ((150, 70), (110, 60), (90, 50)):
        out = compress_pdf(data, dpi=dpi, quality=quality)   # always from the original: no double JPEG loss
        if len(out) <= limit:
            break
    return out


async def shrink_data_url(data_url, limit: int):
    """Same as shrink_to_fit for a 'data:application/pdf;base64,...' string (solution PDF sent with a new test)."""
    import asyncio
    import base64
    if not data_url or not data_url.startswith("data:") or "," not in data_url:
        return data_url
    head, b64 = data_url.split(",", 1)
    if len(b64) * 3 // 4 <= limit:
        return data_url
    try:
        raw = base64.b64decode(b64)
        out = await asyncio.to_thread(shrink_to_fit, raw, limit)
    except Exception as e:
        print(f"[pdf-compress] data URL kept as is: {e}")
        return data_url
    return f"{head},{base64.b64encode(out).decode()}"
