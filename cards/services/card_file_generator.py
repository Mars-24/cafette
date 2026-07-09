import os
from reportlab.lib.units import mm
from reportlab.lib.colors import Color
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import mm
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from django.core.files.base import ContentFile
from io import BytesIO
import base64
from django.contrib.staticfiles import finders
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors

CARD_WIDTH = 55 * mm
CARD_HEIGHT = 90 * mm

# Find font files inside static
poppins_regular_path = finders.find("fonts/Poppins/Poppins-Regular.ttf")
poppins_bold_path = finders.find("fonts/Poppins/Poppins-Bold.ttf")
poppins_italic_path = finders.find("fonts/Poppins/Poppins-Italic.ttf")

if not poppins_regular_path:
    raise FileNotFoundError("Poppins-Regular.ttf not found in static.")

pdfmetrics.registerFont(TTFont("Poppins", poppins_regular_path))
pdfmetrics.registerFont(TTFont("Poppins-Bold", poppins_bold_path))
pdfmetrics.registerFont(TTFont("Poppins-Italic", poppins_italic_path))

def generate_card_pdf(card):

    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=(CARD_WIDTH, CARD_HEIGHT))

    # Background
    c.setFillColorRGB(1, 1, 1)
    c.rect(0, 0, CARD_WIDTH, CARD_HEIGHT, fill=1, stroke=0)

    PADDING = 5 * mm
    font_regular = "Poppins"
    font_bold = "Poppins-Bold"

    # Start vertical cursor (top inside padding)
    current_y = CARD_HEIGHT - PADDING

    center_x = CARD_WIDTH / 2

    # -------------------------
    # LOGO
    # -------------------------
    logo_path = finders.find("imgs/brand/icon.png")
    if not logo_path:
        raise FileNotFoundError("Logo not found.")

    logo = ImageReader(logo_path)
    logo_size = 14 * mm

    current_y -= logo_size
    c.drawImage(
        logo,
        center_x - (logo_size / 2),
        current_y,
        logo_size,
        logo_size,
        mask="auto",
    )

    current_y -= 6 * mm

    # -------------------------
    # TITLE
    # -------------------------
    c.setFont(font_bold, 12)
    c.setFillColorRGB(0.2, 0.15, 0.1)
    c.drawCentredString(
        center_x,
        current_y,
        "La Cafête"
    )

    current_y -= 4 * mm

    c.setFont("Times-Italic", 8.5)
    c.drawCentredString(
        center_x,
        current_y,
        "by l’Escale Africaine"
    )

    current_y -= 2 * mm

    # -------------------------
    # QR CODE
    # -------------------------
    qr_base64 = card.get_qr_base64()
    qr_data = base64.b64decode(qr_base64.split(",")[1])
    qr_img = ImageReader(BytesIO(qr_data))

    qr_size = 28 * mm  # slightly reduced

    current_y -= qr_size

    qr_x = center_x - (qr_size / 2)

    c.saveState()
    c.drawImage(qr_img, qr_x, current_y, qr_size, qr_size)
    c.restoreState()

    current_y -= 6 * mm

    # -------------------------
    # CARD NUMBER
    # -------------------------
    formatted_card_number = str(card.formatted_card_number).zfill(5)

    c.setFont(font_bold, 12)
    c.setFillColorRGB(0, 0, 0)
    c.drawCentredString(
        center_x,
        current_y,
        formatted_card_number
    )

    current_y -= 4 * mm

    # -------------------------
    # DIVIDER LINE
    # -------------------------
    line_margin = 4 * mm

    c.setStrokeColorRGB(0.7, 0.65, 0.6)
    c.setLineWidth(0.8)

    c.line(
        line_margin,
        current_y,
        CARD_WIDTH - line_margin,
        current_y,
    )

    current_y -= 4 * mm


    # -------------------------
    # DISCLAIMER (wrapped & centered)
    # -------------------------

    disclaimer_text = (
        "Si vous retrouvez cette carte, merci de contacter "
        "l’Escale Africaine au 91 08 11 11"
    )

    style = ParagraphStyle(
        name="DisclaimerStyle",
        fontName="Times-Italic",
        fontSize=6.5,
        leading=9,
        textColor=colors.Color(0.35, 0.35, 0.35),
        alignment=1,  # 0=left, 1=center, 2=right
    )

    para = Paragraph(disclaimer_text, style)

    # Define a wrapping width inside padding
    text_width = CARD_WIDTH - (2 * PADDING)

    # Calculate paragraph height
    w, h = para.wrap(text_width, 50 * mm)

    # Draw centered inside padding
    para.drawOn(
        c,
        PADDING,
        current_y - h
    )


    # Finalize
    c.showPage()
    c.save()

    buffer.seek(0)

    filename = f"card_{card.card_number}_v{card.qr_version}.pdf"

    return ContentFile(buffer.read(), name=filename)
