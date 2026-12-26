"""Exercise the configured OCR model with a generated, fictional invoice only."""

from PIL import Image, ImageDraw, ImageFont
import io
import tempfile
from datetime import date
from pathlib import Path
from operations.receipts import receive, correct


def main():
    image = Image.new("RGB", (1200, 800), "white")
    draw = ImageDraw.Draw(image)
    draw.multiline_text(
        (40, 60),
        f"""SEVENS TEST SUPPLY LTD
Invoice TEST-1278                    {date.today()}

Description          Qty     Unit price     Amount
Rice (10 kg bag)     2 bags      80.00      160.00
Sugar (1 kg bag)     1 bag       20.00       20.00

Total HKD                                   180.00""",
        fill="black",
        spacing=20,
        font=ImageFont.truetype("consola.ttf", 34),
    )
    with tempfile.TemporaryDirectory() as tmp:
        for fmt in ("JPEG", "PDF"):
            data = io.BytesIO()
            image.save(data, format=fmt)
            r = receive(Path(tmp), data.getvalue(), 1, "sevens")
            print(fmt, r["total"], r["date"], len(r["items"] or []), r["issues"])
            if r["total"] != 180 or len(r["items"]) != 2:
                raise ValueError("OCR mismatch")
            assert receive(Path(tmp), data.getvalue(), 1, "sevens") == r
            assert correct(Path(tmp), r, 1, "total", "182")["issues"]


if __name__ == "__main__":
    main()
