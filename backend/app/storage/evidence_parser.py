import re
from io import BytesIO
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

MAX_BYTES = 8 * 1024 * 1024
MIMES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".pdf": "application/pdf",
    ".webp": "image/webp",
}


class EvidenceParser:
    def __init__(self, vlm=None):
        self.vlm = vlm

    def parse(self, data, filename, mime):
        if not data or len(data) > MAX_BYTES:
            raise ValueError("empty or oversized evidence")
        flags = []
        meta = {"bytes": len(data), "flags": flags}
        text = ""
        try:
            if data.startswith(b"%PDF-"):
                pdf = PdfReader(BytesIO(data))
                if pdf.is_encrypted or len(pdf.pages) > 30:
                    raise ValueError
                text = "\n".join(
                    (page.extract_text() or "")[:2000] for page in pdf.pages
                )
                actual = "application/pdf"
                meta.update(kind="pdf", pages=len(pdf.pages))
            else:
                with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as img:
                    actual = Image.MIME[img.format]
                    if img.width * img.height > 20000000:
                        raise ValueError
                    img.load()
                    exif = img.getexif()
                    software = str(exif.get(305, ""))[:120]
                    meta.update(
                        kind="image",
                        width=img.width,
                        height=img.height,
                        exif={
                            "software": software,
                            "datetime": str(exif.get(306, ""))[:40],
                            "gps_present": 34853 in exif,
                        },
                    )
                    if re.search("photoshop|gimp|editor|美图", software, re.IGNORECASE):
                        flags.append("exif_edited")
        except Exception as exc:
            raise ValueError("unsupported, invalid or oversized image/PDF") from exc
        if actual != mime or MIMES.get(Path(filename).suffix.lower()) != actual:
            flags.append("mime_mismatch")
        if self.vlm and meta["kind"] == "image":
            try:
                text = str(self.vlm(data, actual))
            except Exception:  # noqa: BLE001 - optional VLM hook may fail independently
                flags.append("vlm_unavailable")
        meta.update(mime=actual, text=text[:4000])
        return meta


def observations(text):
    amount = re.search(
        r"(?:金额|实付|amount|CNY|￥|¥)\s*[:：]?\s*(\d{1,8}(?:\.\d{1,2})?)",
        text,
        re.IGNORECASE,
    )
    tracking = re.search(
        r"(?:运单号?|tracking)\s*[:：]?\s*([a-z0-9-]{5,40})", text, re.IGNORECASE
    )
    return {
        "observed_amount": float(amount[1]) if amount else None,
        "observed_tracking": tracking[1] if tracking else None,
    }
