"""Scanned-PDF detection and Cloudinary public-id parsing (no network, no DB)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pymupdf
from services.pdf_importer_service import pdf_text_check, SCANNED_PDF_MESSAGE
from services.media_service import public_id_from_url


def text_pdf():
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 72), f"Q{i + 1}. A particle moves along a straight line with velocity v = 3t^2. (A) 4 (B) 6")
    return doc.tobytes()


def scanned_pdf():
    # pages that are only a picture (rendered from a text page), like a scan
    src = pymupdf.open(stream=text_pdf(), filetype="pdf")
    doc = pymupdf.open()
    for p in src:
        pix = p.get_pixmap(dpi=72)
        doc.new_page(width=p.rect.width, height=p.rect.height).insert_image(p.rect, pixmap=pix)
    return doc.tobytes()


assert pdf_text_check(text_pdf()) is None
assert pdf_text_check(scanned_pdf()) == SCANNED_PDF_MESSAGE
assert "could not be opened" in pdf_text_check(b"not a pdf")

u = "https://res.cloudinary.com/demo/image/upload/f_auto,q_auto/v1712345/quizee/abc_123.png"
assert public_id_from_url(u) == "quizee/abc_123", public_id_from_url(u)
assert public_id_from_url("https://res.cloudinary.com/demo/image/upload/v1/x.jpg") == "x"
assert public_id_from_url("https://example.com/a.png") is None
print("test_scanned_pdf_and_media PASSED")
