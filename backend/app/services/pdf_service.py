from datetime import UTC
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from app.models.certificate import Certificate


def render_certificate_pdf(certificate: Certificate) -> bytes:
    buffer = BytesIO()
    page_width, page_height = landscape(letter)
    pdf = canvas.Canvas(buffer, pagesize=(page_width, page_height))
    pdf.setTitle("Quiz completion certificate")

    pdf.setFillColor(colors.HexColor("#0f172a"))
    pdf.rect(0, 0, page_width, page_height, fill=1, stroke=0)
    pdf.setStrokeColor(colors.HexColor("#22d3ee"))
    pdf.setLineWidth(3)
    pdf.rect(0.35 * inch, 0.35 * inch, page_width - 0.7 * inch, page_height - 0.7 * inch)

    styles = getSampleStyleSheet()
    header_style = ParagraphStyle(
        "CertificateHeader",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#67e8f9"),
        alignment=TA_CENTER,
        fontName="Helvetica-Bold",
        fontSize=15,
    )
    recipient_style = ParagraphStyle(
        "CertificateRecipient",
        parent=styles["Title"],
        textColor=colors.white,
        alignment=TA_CENTER,
        fontName="Helvetica-Bold",
        fontSize=30,
        leading=38,
    )
    quiz_style = ParagraphStyle(
        "CertificateQuiz",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#cbd5e1"),
        alignment=TA_CENTER,
        fontName="Helvetica",
        fontSize=20,
        leading=26,
    )

    header = Paragraph("QUIZ MANAGEMENT SYSTEM", header_style)
    header.wrap(page_width, 40)
    header.drawOn(pdf, 0, page_height - 1.25 * inch)
    pdf.setFillColor(colors.HexColor("#94a3b8"))
    pdf.setFont("Helvetica", 13)
    pdf.drawCentredString(page_width / 2, page_height - 1.8 * inch, "CERTIFICATE OF ACHIEVEMENT")
    pdf.setFont("Helvetica", 11)
    pdf.drawCentredString(page_width / 2, page_height - 2.45 * inch, "This certifies that")

    recipient = Paragraph(escape(certificate.recipient_name), recipient_style)
    _, recipient_height = recipient.wrap(page_width - 1.5 * inch, page_height)
    recipient.drawOn(pdf, 0.75 * inch, page_height - 2.65 * inch - recipient_height)
    pdf.setStrokeColor(colors.HexColor("#334155"))
    pdf.line(
        1.7 * inch,
        page_height - 3.45 * inch,
        page_width - 1.7 * inch,
        page_height - 3.45 * inch,
    )

    pdf.setFillColor(colors.HexColor("#94a3b8"))
    pdf.setFont("Helvetica", 11)
    pdf.drawCentredString(page_width / 2, page_height - 3.85 * inch, "successfully passed")
    quiz = Paragraph(escape(certificate.quiz_title), quiz_style)
    _, quiz_height = quiz.wrap(page_width - 1.5 * inch, page_height)
    quiz.drawOn(pdf, 0.75 * inch, page_height - 4.0 * inch - quiz_height)

    pdf.setFillColor(colors.HexColor("#67e8f9"))
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawCentredString(
        page_width / 2,
        1.45 * inch,
        f"Score: {certificate.percentage_snapshot:.2f}%",
    )
    pdf.setFillColor(colors.HexColor("#cbd5e1"))
    pdf.setFont("Helvetica", 9)
    pdf.drawCentredString(
        page_width / 2,
        1.08 * inch,
        f"Issued {certificate.issued_at.astimezone(UTC).strftime('%Y-%m-%d %H:%M UTC')}  |  "
        f"Verification code: {certificate.verification_code}",
    )

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
