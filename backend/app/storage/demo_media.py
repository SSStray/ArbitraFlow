from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont


def _font(size: int):
    return ImageFont.load_default(size=size)


def _draw_barcode(draw: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int, seed: str):
    x = x0
    idx = 0
    while x < x0 + w - 4:
        code = ord(seed[idx % len(seed)]) + idx * 7
        bar_w = 2 if (code % 3) else 4
        gap = 2 if ((code // 3) % 2) else 3
        if x + bar_w <= x0 + w:
            draw.rectangle((x, y0, x + bar_w, y0 + h), fill="#1C1917")
        x += bar_w + gap
        idx += 1


@lru_cache(maxsize=2)
def buyer_unboxing_png() -> bytes:
    """Generate a realistic buyer unboxing photo showing empty charging-case slot, 310g scale, and SF52006177 waybill."""
    img = Image.new("RGB", (760, 480), "#E7E2D8")
    draw = ImageDraw.Draw(img)

    # Subtle matte desk texture lines
    for y in range(44, 480, 24):
        draw.line((0, y, 760, y), fill="#DFD9CD", width=1)

    # Top camera timestamp header strip
    draw.rectangle((0, 0, 760, 40), fill="#1F2429")
    draw.text((16, 11), "BUYER UNBOXING EVIDENCE  |  2026-01-16 10:42:18", fill="#F5F3EE", font=_font(15))
    draw.text((570, 11), "ORDER #SF52006177", fill="#FBBF24", font=_font(15))

    # Left: Open retail earbuds box on desk (with shadow)
    draw.rounded_rectangle((34, 68, 412, 444), radius=14, fill="#CFC8BC")
    draw.rounded_rectangle((28, 62, 406, 438), radius=14, fill="#FAF8F4", outline="#C8C2B8", width=2)
    draw.rectangle((44, 78, 390, 114), fill="#1E293B")
    draw.text((58, 87), "ANC EARBUDS PRO  -  RETAIL TRAY", fill="#F8FAFC", font=_font(16))

    # Inner molded tray
    draw.rounded_rectangle((46, 128, 388, 418), radius=10, fill="#EAE6DE", outline="#D4CEC3", width=2)

    # Left & Right earbud cavities (present)
    draw.rounded_rectangle((68, 150, 198, 250), radius=12, fill="#DCD6CB", outline="#C5BEB2", width=2)
    draw.rounded_rectangle((236, 150, 366, 250), radius=12, fill="#DCD6CB", outline="#C5BEB2", width=2)
    # Draw L earbud
    draw.ellipse((104, 170, 162, 224), fill="#26292E", outline="#0F172A", width=2)
    draw.rounded_rectangle((128, 204, 146, 242), radius=5, fill="#26292E")
    draw.ellipse((118, 184, 134, 198), fill="#64748B")
    draw.text((78, 156), "L  OK", fill="#166534", font=_font(14))
    # Draw R earbud
    draw.ellipse((272, 170, 330, 224), fill="#26292E", outline="#0F172A", width=2)
    draw.rounded_rectangle((288, 204, 306, 242), radius=5, fill="#26292E")
    draw.ellipse((300, 184, 316, 198), fill="#64748B")
    draw.text((246, 156), "R  OK", fill="#166534", font=_font(14))

    # Charging case recessed cavity (EMPTY! Highlighted in crimson)
    draw.rounded_rectangle((84, 276, 350, 394), radius=18, fill="#D5CFC4", outline="#B91C1C", width=3)
    draw.line((104, 294, 330, 376), fill="#DC2626", width=2)
    draw.line((330, 294, 104, 376), fill="#DC2626", width=2)
    draw.rounded_rectangle((112, 316, 322, 354), radius=6, fill="#FEF2F2", outline="#DC2626", width=2)
    draw.text((126, 326), "MISSING: CHARGING CASE", fill="#B91C1C", font=_font(15))
    draw.text((130, 399), "SLOT EMPTY ON UNBOXING", fill="#991B1B", font=_font(13))

    # Top right: Digital parcel scale showing 310.0 g
    draw.rounded_rectangle((434, 68, 734, 244), radius=14, fill="#CFC8BC")
    draw.rounded_rectangle((428, 62, 728, 238), radius=14, fill="#F4F3F0", outline="#B8B2A7", width=2)
    draw.text((446, 76), "DIGITAL SCALE READING", fill="#475569", font=_font(14))
    draw.rounded_rectangle((446, 102, 710, 182), radius=8, fill="#0F172A", outline="#334155", width=2)
    draw.text((472, 118), "310.0 g", fill="#F87171", font=_font(44))
    draw.rounded_rectangle((446, 194, 710, 224), radius=6, fill="#FEF2F2", outline="#FECACA", width=1)
    draw.text((458, 201), "CATALOG STD: 620 g  (-50.0%)", fill="#B91C1C", font=_font(14))

    # Bottom right: Express waybill label on parcel box
    draw.rounded_rectangle((434, 266, 734, 444), radius=10, fill="#C5A880", outline="#A68A62", width=2)
    draw.rounded_rectangle((446, 278, 722, 432), radius=4, fill="#FFFFFF", outline="#CBD5E1", width=1)
    draw.rectangle((446, 278, 722, 308), fill="#111827")
    draw.text((458, 285), "SF EXPRESS  |  WAYBILL", fill="#FFFFFF", font=_font(15))
    draw.text((458, 318), "TRACKING NO:", fill="#64748B", font=_font(12))
    draw.text((458, 336), "SF52006177", fill="#0F172A", font=_font(24))
    draw.text((626, 342), "WT: 0.31kg", fill="#B91C1C", font=_font(14))
    _draw_barcode(draw, 458, 372, 248, 44, "SF52006177")

    out = BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


@lru_cache(maxsize=2)
def merchant_wms_slip_png() -> bytes:
    """Generate a realistic merchant WMS packing slip scan showing mismatched tracking SF52006178."""
    img = Image.new("RGB", (760, 480), "#D6D9DF")
    draw = ImageDraw.Draw(img)

    # Subtle paper drop shadow and white warehouse document sheet
    draw.rounded_rectangle((42, 30, 726, 456), radius=6, fill="#B6BCC6")
    draw.rounded_rectangle((34, 22, 718, 448), radius=6, fill="#FDFDFB", outline="#CBD5E1", width=2)

    # Document header
    draw.rectangle((34, 22, 718, 78), fill="#1E293B")
    draw.text((54, 36), "WMS OUTBOUND PACKING & QC SLIP", fill="#F8FAFC", font=_font(20))
    draw.text((558, 40), "WH-SH-02", fill="#93C5FD", font=_font(17))

    # Top metadata box
    draw.rectangle((54, 96, 698, 198), fill="#F8FAFC", outline="#CBD5E1", width=1)
    draw.line((376, 96, 376, 198), fill="#CBD5E1", width=1)
    draw.line((54, 146, 698, 146), fill="#CBD5E1", width=1)

    # Highlighted waybill field (SF52006178 - mismatches SF52006177!)
    draw.text((66, 104), "WAYBILL / TRACKING NO.", fill="#64748B", font=_font(12))
    draw.rounded_rectangle((66, 120, 270, 142), radius=4, fill="#FEF3C7", outline="#D97706", width=1)
    draw.text((74, 122), "SF52006178", fill="#92400E", font=_font(16))

    draw.text((390, 104), "SKU / PRODUCT CODE", fill="#64748B", font=_font(12))
    draw.text((390, 122), "ANC-EARBUDS-PRO-2026", fill="#0F172A", font=_font(15))

    draw.text((66, 154), "PACKED TIMESTAMP", fill="#64748B", font=_font(12))
    draw.text((66, 172), "2026-01-14 07:35:11 UTC+8", fill="#0F172A", font=_font(15))

    draw.text((390, 154), "CATALOG STANDARD WEIGHT", fill="#64748B", font=_font(12))
    draw.text((390, 172), "620 g  (NO CARRIER SCALE PHOTO)", fill="#0F172A", font=_font(15))

    # Item checklist table
    draw.rectangle((54, 214, 698, 244), fill="#E2E8F0", outline="#CBD5E1", width=1)
    draw.text((66, 222), "CHECKLIST ITEM", fill="#334155", font=_font(14))
    draw.text((430, 222), "QTY", fill="#334155", font=_font(14))
    draw.text((530, 222), "WMS STATUS", fill="#334155", font=_font(14))

    rows = [
        ("[x] Wireless ANC Earbuds (L + R)", "1 set", "SCAN OK"),
        ("[x] MagSafe Charging Case", "1 pcs", "SCAN OK"),
        ("[x] USB-C Cable & Silicone Eartips", "1 set", "SCAN OK"),
    ]
    for idx, (label, qty, status) in enumerate(rows):
        y = 244 + idx * 34
        draw.rectangle((54, y, 698, y + 34), fill="#FFFFFF", outline="#E2E8F0", width=1)
        draw.text((66, y + 9), label, fill="#0F172A", font=_font(14))
        draw.text((430, y + 9), qty, fill="#334155", font=_font(14))
        draw.text((530, y + 9), status, fill="#15803D", font=_font(14))

    # Footer: Barcode + QC Stamp
    draw.text((54, 362), "MANIFEST BARCODE (SF52006178):", fill="#475569", font=_font(12))
    _draw_barcode(draw, 54, 380, 320, 48, "SF52006178")

    # Circular red warehouse QC stamp
    cx, cy, r = 590, 392, 46
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline="#B91C1C", width=3)
    draw.ellipse((cx - r + 5, cy - r + 5, cx + r - 5, cy + r - 5), outline="#DC2626", width=1)
    draw.text((cx - 33, cy - 22), "QC PASS", fill="#B91C1C", font=_font(15))
    draw.text((cx - 34, cy - 2), "WH-SH-02", fill="#B91C1C", font=_font(13))
    draw.text((cx - 34, cy + 14), "2026-01-14", fill="#B91C1C", font=_font(12))

    out = BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()
