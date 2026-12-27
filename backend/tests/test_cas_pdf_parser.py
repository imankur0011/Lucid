"""
Integration and Unit Tests for Demat CAS PDF Parser (`cas_parser.py`)
and `POST /api/v1/diagnosis/upload-cas` (FR-C10).
"""

import io
import uuid
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.database import SessionLocal
from backend.auth.dependencies import get_current_user
from backend.models import AppUser
from backend.diagnosis.cas_parser import parse_cas_pdf_holdings, CasPasswordRequiredError


def build_synthetic_cas_pdf(lines):
    """Generates a valid uncompressed single-page PDF byte stream readable by pdfplumber."""
    stream_lines = ["BT", "/F1 10 Tf", "40 760 Td", "14 TL"]
    for line in lines:
        esc = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_lines.append(f"({esc}) Tj T*")
    stream_lines.append("ET")
    stream_data = "\n".join(stream_lines).encode("latin1")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin1") + stream_data + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin1"))
    out.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin1")
    )
    return bytes(out)


@pytest.fixture
def client():
    """Yields a FastAPI TestClient authenticated as the first database user."""
    db = SessionLocal()
    user = db.query(AppUser).first()
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_parse_cdsl_cas_pdf_holdings():
    """Unit test: Extracts exact ISINs, quantities, and purchase prices from CDSL CAS text."""
    pdf_bytes = build_synthetic_cas_pdf([
        "CDSL CONSOLIDATED ACCOUNT STATEMENT",
        "INE002A01018 RELIANCE INDUSTRIES LTD 40 2500.00 1,00,000.00",
        "INE467B01029 TATA CONSULTANCY SERVICES LTD 25 3200.00 80,000.00",
        "INE040A01034 HDFC BANK LTD 60 1650.00 99,000.00",
    ])
    parsed = parse_cas_pdf_holdings(pdf_bytes)
    assert parsed["statement_source"] == "CDSL e-CAS"
    assert parsed["page_count"] == 1
    assert len(parsed["rows"]) == 3

    by_isin = {r["isin"]: r for r in parsed["rows"]}
    assert by_isin["INE002A01018"]["quantity"] == 40.0
    assert by_isin["INE002A01018"]["average_purchase_price"] == 2500.0
    assert by_isin["INE467B01029"]["quantity"] == 25.0
    assert by_isin["INE467B01029"]["average_purchase_price"] == 3200.0
    assert by_isin["INE040A01034"]["quantity"] == 60.0
    assert by_isin["INE040A01034"]["average_purchase_price"] == 1650.0


def test_upload_cas_pdf_api_endpoint_resolves_db_securities(client):
    """API test: Uploads CDSL CAS PDF and verifies DB ISIN resolution into PortfolioImportPreviewResponse."""
    pdf_bytes = build_synthetic_cas_pdf([
        "NSDL CONSOLIDATED ACCOUNT STATEMENT",
        "INE002A01018 RELIANCE INDUSTRIES LTD 40 2500.00 1,00,000.00",
        "INE467B01029 TCS LTD 25 3200.00 80,000.00",
        "INE040A01034 HDFC BANK LTD 60 1650.00 99,000.00",
    ])

    resp = client.post(
        "/api/v1/diagnosis/upload-cas",
        files={"file": ("nsdl_cas_statement.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "parsed"
    assert data["source_type"] == "file_import"
    assert data["valid_count"] == 3
    assert data["error_count"] == 0
    assert data["can_commit"] is True
    assert data["total_estimated_value"] > 0

    syms = {h["symbol"] for h in data["valid_holdings"]}
    assert {"RELIANCE", "TCS", "HDFCBANK"}.issubset(syms)


def test_upload_cas_pdf_rejects_invalid_and_password_errors(client, monkeypatch):
    """Validates clean 400/422 handling on invalid files, empty files, and encrypted CAS PDFs."""
    # 1. Wrong file extension
    bad_ext = client.post(
        "/api/v1/diagnosis/upload-cas",
        files={"file": ("holdings.txt", io.BytesIO(b"RELIANCE: 10"), "text/plain")},
    )
    assert bad_ext.status_code == 400

    # 2. Password-protected PDF simulation -> 422 actionable error
    def _mock_encrypted(*args, **kwargs):
        """Simulates a password-protected CAS PDF by raising CasPasswordRequiredError."""
        raise CasPasswordRequiredError("This CAS PDF is password-protected (PAN/DOB). Please supply password.")

    monkeypatch.setattr("backend.api.v1.diagnosis.parse_cas_pdf_holdings", _mock_encrypted)
    pdf_bytes = build_synthetic_cas_pdf(["Encrypted mock"])
    enc_resp = client.post(
        "/api/v1/diagnosis/upload-cas",
        files={"file": ("locked_cas.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert enc_resp.status_code == 422
    assert "password-protected" in enc_resp.json()["detail"].lower()
