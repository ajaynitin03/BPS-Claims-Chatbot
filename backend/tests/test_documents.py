import pytest

from app.services.documents.parser import DocumentRejected, parse_document
from app.services.synthetic.generator import generate_applications, generate_claims

MB = 1024 * 1024


def test_valid_document_fields_and_type():
    p = parse_document("x.txt", b"Document Type: Driver License\nFull Name: Avery Testwell\n", MB)
    assert p.detected_doc_type == "drivers_license" and p.fields["full_name"] == "Avery Testwell"
    assert p.readability == 1.0


@pytest.mark.parametrize("name,data", [
    ("a.exe", b"MZ"), ("a.docx", b"PK"), ("a.png", b"not an image"), ("a", b"x"), ("a.txt", b""), ("a.pdf", b"not a pdf"),
    ("a.txt", b"\x00\x01binary"), ("a.json", b"{bad"), ("a.txt", b"x" * (MB + 1)),
])
def test_unsupported_or_malformed_documents_rejected(name, data):
    with pytest.raises(DocumentRejected):
        parse_document(name, data, MB)


def test_extraction_accuracy_on_clean_synthetic_documents():
    """Parser accuracy against generator ground truth (synthetic templates only; not a production claim)."""
    checked = correct = 0
    for app in generate_applications(20261127):
        if app.archetype != "clean_fast_track":
            continue
        for d in app.documents:
            fields = parse_document(d.filename, d.text.encode(), MB).fields
            for key in ("vin", "year", "roof_age_years"):
                if key in fields and key in app.data["exposure"]:
                    checked += 1
                    correct += fields[key] == str(app.data["exposure"][key])
    assert checked > 10 and correct == checked


def test_generator_is_reproducible():
    a, b = generate_applications(7), generate_applications(7)
    assert [(x.application_number, x.data, [d.text for d in x.documents]) for x in a] == \
           [(x.application_number, x.data, [d.text for d in x.documents]) for x in b]
    assert len(generate_claims(7)) >= 30
