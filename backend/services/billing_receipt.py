"""
Payment receipt (bill) PDF for one paid pass. Simple receipt: the seller is not GST-registered,
so no GSTIN / tax split, and no business address. Built in memory with PyMuPDF.
"""
from datetime import datetime, timedelta
from typing import Optional

import pymupdf

from database.config import settings

SELLER = "QuiZee (run by Ayush Kumar)"


def _ist(dt: Optional[datetime], with_time: bool = True) -> str:
    if not dt:
        return "-"
    d = dt + timedelta(hours=5, minutes=30)
    return d.strftime("%d %b %Y, %I:%M %p IST") if with_time else d.strftime("%d %b %Y")


def receipt_number(payment) -> str:
    when = payment.paid_at or payment.created_at or datetime.utcnow()
    return f"QZ-{when.strftime('%Y%m%d')}-{payment.id.replace('-', '')[:8].upper()}"


def _site() -> str:
    url = (settings.frontend_url or "").split(",")[0].strip().rstrip("/")
    return url or "https://quizee-family.vercel.app"


def build_receipt_pdf(payment, student_name: str, student_email: str, plan_name: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)   # A4
    ink, muted, brand, line = (0.07, 0.09, 0.15), (0.40, 0.45, 0.53), (0.39, 0.40, 0.95), (0.88, 0.90, 0.93)
    x0, x1 = 56, 539

    def text(x, y, s, size=11, bold=False, color=ink):
        page.insert_text((x, y), s, fontsize=size, fontname="hebo" if bold else "helv", color=color)

    def right(y, s, size=11, bold=False, color=ink):
        w = pymupdf.get_text_length(s, fontname="hebo" if bold else "helv", fontsize=size)
        text(x1 - w, y, s, size, bold, color)

    # header band
    page.draw_rect(pymupdf.Rect(0, 0, 595, 110), color=None, fill=brand)
    page.insert_text((x0, 58), "QuiZee", fontsize=28, fontname="hebo", color=(1, 1, 1))
    page.insert_text((x0, 82), "JEE mock tests", fontsize=11, fontname="helv", color=(0.92, 0.93, 1))
    w = pymupdf.get_text_length("PAYMENT RECEIPT", fontname="hebo", fontsize=16)
    page.insert_text((x1 - w, 58), "PAYMENT RECEIPT", fontsize=16, fontname="hebo", color=(1, 1, 1))

    y = 150
    text(x0, y, "Receipt no.", 10, color=muted); text(300, y, "Date", 10, color=muted)
    y += 16
    text(x0, y, receipt_number(payment), 12, True); text(300, y, _ist(payment.paid_at or payment.created_at), 12, True)

    y += 36
    text(x0, y, "From", 10, color=muted); text(300, y, "Billed to", 10, color=muted)
    y += 16
    text(x0, y, SELLER, 12, True); text(300, y, (student_name or "-")[:40], 12, True)
    y += 16
    text(x0, y, _site().split("://")[-1], 10, color=muted); text(300, y, (student_email or "-")[:48], 10, color=muted)

    # item table
    y += 40
    page.draw_rect(pymupdf.Rect(x0, y - 16, x1, y + 8), color=None, fill=(0.95, 0.96, 0.98))
    text(x0 + 10, y, "Description", 10, True, muted); right(y, "Amount  ", 10, True, muted)
    y += 30
    amount = f"Rs. {payment.amount_paise / 100:,.2f}"
    text(x0 + 10, y, f"{plan_name} plan - {payment.days} days access", 12, True)
    right(y, amount + "  ", 12, True)
    y += 16
    start = (payment.access_until - timedelta(days=payment.days)) if payment.access_until else None
    if payment.access_until:
        text(x0 + 10, y, f"Valid {_ist(start, False)} to {_ist(payment.access_until, False)}  ·  one-time payment, no auto-renewal", 9.5, color=muted)
    y += 18
    page.draw_line((x0, y), (x1, y), color=line, width=1)
    y += 26
    text(330, y, "Total paid", 12, True); right(y, amount + "  ", 14, True, brand)
    y += 10
    page.draw_line((330, y + 6), (x1, y + 6), color=line, width=1)

    # payment details
    y += 44
    text(x0, y, "Payment details", 11, True)
    rows = [
        ("Paid via", "Razorpay"),
        ("Payment ID", payment.razorpay_payment_id or "-"),
        ("Order ID", payment.razorpay_order_id or "-"),
        ("Status", "Paid"),
    ]
    for k, v in rows:
        y += 18
        text(x0, y, k, 10, color=muted); text(170, y, v, 10)

    # notes
    y += 44
    for s in (
        "No GST has been charged: the seller is not registered under GST.",
        f"Refunds follow our refund policy: {_site()}/refund.html",
        f"Questions about this payment: {_site()}/contact.html",
        "This is a computer-generated receipt and needs no signature.",
    ):
        text(x0, y, s, 9.5, color=muted)
        y += 15

    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return out
