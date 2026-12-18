"""Stateless payment-success function. Runtime and trigger are separate."""
from io import BytesIO
from uuid import UUID

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF
from reportlab.pdfgen.canvas import Canvas

from libs.platform_common.tickets import artifact, sign, ticket_keys


def pdf(tenant, ticket, order):
    output = BytesIO()
    page = Canvas(output, pagesize=(360, 480), invariant=True)
    page.setTitle("EventHub admission ticket")
    page.setFillColorRGB(0.05, 0.12, 0.24)
    page.rect(0, 384, 360, 96, fill=1, stroke=0)
    page.setFillColorRGB(1, 1, 1)
    page.setFont("Helvetica-Bold", 25)
    page.drawString(26, 435, "EventHub")
    page.setFont("Helvetica", 12)
    page.drawString(26, 408, "ADMISSION  /  ONE ENTRY")
    graphic = Drawing(260, 260)
    graphic.add(QrCodeWidget(sign(tenant, ticket), barWidth=260, barHeight=260))
    renderPDF.draw(graphic, page, 50, 115)
    page.setFillColorRGB(0.05, 0.12, 0.24)
    page.setFont("Helvetica-Bold", 12)
    page.drawCentredString(180, 96, "Present this code at the entrance")
    page.setFont("Helvetica", 9)
    page.drawString(26, 60, f"Ticket   {ticket}")
    page.drawString(26, 40, f"Order   {order}")
    page.save()
    return output.getvalue()


def handler(message, save=artifact):
    if message["event_type"] != "PaymentSucceeded" or message["version"] != 1:
        raise ValueError("Unsupported message")
    tenant = UUID(message["tenant_id"])
    order = UUID(message["payload"]["stream_id"])
    quantity = message["payload"]["data"]["quantity"]
    if type(quantity) is not int or not 1 <= quantity <= 100:
        raise ValueError("Unsupported quantity")
    for ticket in ticket_keys(order, quantity):
        save(tenant, ticket, pdf(tenant, ticket, order))
