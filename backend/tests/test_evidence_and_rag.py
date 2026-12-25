from datetime import date
from io import BytesIO

import pytest
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.rag.policy_rag import PolicyHybridRAG
from app.schemas.domain import PartyRole
from app.storage.evidence_parser import EvidenceParser


def png():
    buf = BytesIO()
    exif = Image.Exif()
    exif[305] = "Gimp editor"
    Image.new("RGB", (40, 30)).save(buf, format="PNG", exif=exif)
    return buf.getvalue()


def pdf():
    buf = BytesIO()
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 10 100 Td (amount: 620 tracking: ABC23456) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    writer.write(buf)
    return buf.getvalue()


def test_png_exif_mismatch_and_fallback():
    def fail(*_):
        raise TimeoutError

    info = EvidenceParser(fail).parse(png(), "x.pdf", "application/pdf")
    assert info["width"] == 40 and info["mime"] == "image/png"
    assert sorted(info["flags"]) == ["exif_edited", "mime_mismatch", "vlm_unavailable"]
    with pytest.raises(ValueError):
        EvidenceParser().parse(b"invalid", "x.png", "image/png")


def test_pdf_parse_store_and_hash(service, cid):
    data = pdf()
    evidence = service.upload(
        cid,
        PartyRole.MERCHANT,
        "other",
        data=data,
        filename="test.pdf",
        mime="application/pdf",
    )
    assert evidence["item"]["observed_amount"] == 620
    assert evidence["item"]["observed_tracking"] == "ABC23456"
    assert service.store.get(evidence["raw_path"]) == data
    assert b"ABC23456" not in service.store.get(evidence["redacted_path"])
    assert service.store.put("raw-evidence", data) == evidence["raw_path"]
    assert evidence["redacted_path"].split("/")[1] != evidence["raw_path"].split("/")[1]
    with pytest.raises(ValueError):
        service.store.get("../data")


def test_policy_as_of_and_ablation():
    rag = PolicyHybridRAG()
    for mode in ("hybrid", "dense", "bm25"):
        matches = rag.search("生鲜水果腐坏发霉", mode=mode, k=99)
        assert (
            matches[0].id == "FRESH-v2"
            and len(matches) >= 24
            and all(c.id.endswith("-v2") for c in matches)
        )
    assert rag.search("快递重量差异", as_of=date(2024, 1, 2))[0].id == "WEIGHT-v1"
    assert any(
        c.id.endswith("-v1") for c in rag.search("简易赔付", active_only=False, k=50)
    )
