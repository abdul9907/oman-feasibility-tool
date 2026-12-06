"""Generate the test PDF: page 1 cover, page 2 typed quotation (text layer), page 3 scanned (image only).

The numbers are the illustrative Case D values; they are test data, not a real vendor quotation.
Run:  python -m tests.fixtures.make_quotation_pdf
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

HERE = Path(__file__).parent
PDF = HERE / "sample_quotation.pdf"

PAGE2 = [
    "TEST DOCUMENT - illustrative values for the Oman feasibility tool (not a real quotation)",
    "Budget offer: hydrated lime plant, design capacity 250 t/day",
    "1. Hydrator with dust scrubber: USD 1,630,000",
    "2. Air classifier & reject mill: USD 1.09 million",
    "3. Product silos, bagging & bulk loading 1,220,000 USD",
    "Power consumption: 25 kWh/t of hydrated lime",
    "Water consumption 0.35 m3/t",
    "Expected utilization 85 %",
    "Plot area required: 1.9 ha",
    "Design life 20 years",
]
PAGE3 = ["Quicklime delivered price OMR 34 per t", "Utility connection charge OMR 50,000"]


def scanned_image(lines):
    img = Image.new("RGB", (1654, 600), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 40)
    except OSError:
        font = ImageFont.load_default()
    for i, t in enumerate(lines):
        d.text((80, 80 + 110 * i), t, fill="black", font=font)
    return img


def build(path=PDF):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(72, 760, "Supplier budget offer (test document)")
    c.showPage()
    c.setFont("Helvetica", 11)
    for i, t in enumerate(PAGE2):
        c.drawString(60, 780 - 22 * i, t)
    c.showPage()
    c.drawImage(ImageReader(scanned_image(PAGE3)), 30, 500, width=535, height=194)
    c.showPage()
    c.save()
    return path


if __name__ == "__main__":
    print(build())
