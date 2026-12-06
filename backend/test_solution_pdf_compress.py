"""
Big solution PDFs (scans / photos) are compressed to fit the 15 MB limit.
Run: python test_solution_pdf_compress.py
"""
import asyncio
import base64
import os

import pymupdf

from services.pdf_compress import compress_pdf, shrink_to_fit, shrink_data_url

LIMIT = 15 * 1024 * 1024


def make_scan_pdf(pages: int) -> bytes:
    """A 'scanned' PDF: every page is a 300 dpi photo with some noise (hard to compress)."""
    src = pymupdf.open()
    p = src.new_page(width=595, height=842)
    p.insert_textbox(pymupdf.Rect(40, 40, 555, 800), "Q1. Solution: a = g(sin37 - mu cos37) = 3.6 m/s^2\n" * 30, fontsize=11)
    base = p.get_pixmap(dpi=300)
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=base.tobytes("png"))
        w, h = base.width, 400    # a noisy photo strip, different on every page
        noise = pymupdf.Pixmap(pymupdf.csRGB, w, h, os.urandom(w * h * 3), 0)
        page.insert_image(pymupdf.Rect(0, 700, 595, 842), stream=noise.tobytes("png"))
    return doc.tobytes()


def main():
    data = make_scan_pdf(6)
    print(f"original: {len(data) / 1e6:.1f} MB")
    assert len(data) > LIMIT, "test PDF should be over the limit"

    out = shrink_to_fit(data, LIMIT)
    print(f"compressed: {len(out) / 1e6:.1f} MB")
    assert len(out) <= LIMIT
    d = pymupdf.open(stream=out, filetype="pdf")
    assert d.page_count == 6

    # small PDF stays untouched
    small = pymupdf.open(); small.new_page(); sb = small.tobytes()
    assert shrink_to_fit(sb, LIMIT) is sb

    # a PDF with only text is never made bigger
    assert len(compress_pdf(sb)) <= len(sb)

    # data URL path (solution PDF sent with a new test)
    url = "data:application/pdf;base64," + base64.b64encode(data).decode()
    url2 = asyncio.run(shrink_data_url(url, LIMIT))
    assert url2.startswith("data:application/pdf;base64,")
    assert len(base64.b64decode(url2.split(",", 1)[1])) <= LIMIT
    assert asyncio.run(shrink_data_url("not a data url", LIMIT)) == "not a data url"
    print("PASSED")


if __name__ == "__main__":
    main()
