"""PDF invoice built with ReportLab."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.website.models import SiteSettings

NAVY = colors.HexColor("#1D2B4A")
GOLD = colors.HexColor("#B8955D")
CREAM = colors.HexColor("#F7F5F1")


def money(v):
    return f"£{v:,.2f}"


def build_invoice_pdf(order):
    site = SiteSettings.load()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Invoice {order.number}", author=site.site_name)
    ss = getSampleStyleSheet()
    h = ParagraphStyle("h", parent=ss["Title"], fontName="Times-Bold", textColor=NAVY, alignment=0, fontSize=22, spaceAfter=2)
    small = ParagraphStyle("s", parent=ss["Normal"], fontSize=9, leading=12, textColor=colors.HexColor("#444444"))
    label = ParagraphStyle("l", parent=small, textColor=GOLD, fontName="Helvetica-Bold", fontSize=8)
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=10, leading=13)

    story = []
    head = Table([[
        Paragraph(site.site_name, h),
        Paragraph(f"<b>INVOICE</b><br/>No. {order.number}<br/>Date: {order.created_at:%d %B %Y}", ParagraphStyle("r", parent=body, alignment=2)),
    ]], colWidths=[100 * mm, 74 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [head, Paragraph(f"{site.address}<br/>{site.phone} · {site.email}", small), Spacer(1, 8 * mm)]

    from xml.sax.saxutils import escape

    ship = "<br/>".join(escape(x) for x in order.shipping_lines)
    bill = "<br/>".join(escape(x) for x in order.billing_lines)
    if order.billing_lines == order.shipping_lines:
        addr_cell = [Paragraph("BILL / SHIP TO", label), Paragraph(ship, body)]
    else:
        addr_cell = [Paragraph("BILL TO", label), Paragraph(bill, body), Spacer(1, 3 * mm),
                     Paragraph("SHIP TO", label), Paragraph(ship, body)]
    info = Table([[
        addr_cell + [Paragraph(f"{escape(order.email)}<br/>{escape(order.phone)}", small)],
        [Paragraph("ORDER", label), Paragraph(
            f"Status: {order.get_status_display()}<br/>Payment: {escape(order.payment_method_label)}<br/>"
            f"Payment status: {order.get_payment_status_display()}" + (f"<br/>Charged: {order.charged}" if order.charged else ""), body)],
    ]], colWidths=[100 * mm, 74 * mm])
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [info, Spacer(1, 8 * mm)]

    rows = [["Item", "SKU", "Qty", "Unit price", "Total"]]
    for item in order.items.all():
        name = Paragraph(f"{escape(item.product_name)}<br/><font size=8 color='#777777'>{escape(item.options)}</font>", body)
        rows.append([name, item.sku, str(item.quantity), money(item.unit_price), money(item.line_total)])
    rows.append(["", "", "", "Subtotal", money(order.subtotal)])
    if order.discount:
        rows.append(["", "", "", f"Discount {order.coupon_code}", "-" + money(order.discount)])
    rows.append(["", "", "", "Delivery", money(order.shipping) if order.shipping else "Free"])
    rows.append(["", "", "", "Total", money(order.total)])
    n = len(rows)
    t = Table(rows, colWidths=[78 * mm, 30 * mm, 14 * mm, 28 * mm, 24 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 1), (-1, n - 5 if order.discount else n - 4), 0.4, colors.HexColor("#DDDDDD")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("FONTNAME", (3, n - 1), (-1, n - 1), "Helvetica-Bold"), ("BACKGROUND", (3, n - 1), (-1, n - 1), CREAM),
        ("TEXTCOLOR", (3, n - 1), (-1, n - 1), NAVY),
    ]))
    story += [t, Spacer(1, 10 * mm), Paragraph(site.footer_note, small),
              Paragraph(f"Thank you for choosing {site.site_name}.", ParagraphStyle("t", parent=small, textColor=GOLD))]
    doc.build(story)
    return buf.getvalue()
