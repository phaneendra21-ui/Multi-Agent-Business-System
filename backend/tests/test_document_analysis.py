"""Tests for multi-format document extraction and Chat document attachment analysis."""
import base64
import io
import uuid
from unittest.mock import patch
from docx import Document
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import login_or_register


def _user(email: str, name: str = "Doc Tester") -> TestClient:
    c = TestClient(app)
    login_or_register(c, email=email, password="StrongPass123!", display_name=name)
    return c


def _make_docx_bytes() -> bytes:
    d = Document()
    d.add_heading("Burger Shop Expansion Brief", level=1)
    d.add_paragraph("Target neighborhood is RT Nagar, Bengaluru with average ticket INR 240.")
    tbl = d.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Channel"
    tbl.cell(0, 1).text = "Fee"
    tbl.cell(1, 0).text = "Zomato"
    tbl.cell(1, 1).text = "22%"
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_docx_extraction_and_chat_attachment_flow():
    owner = _user("doc_owner@stratwise.local", "Doc Owner")
    other = _user("doc_other@stratwise.local", "Doc Other")

    docx_b64 = base64.b64encode(_make_docx_bytes()).decode()
    up = owner.post("/api/ops/assets", json={
        "asset_type": "document",
        "title": "Expansion Brief",
        "filename": "expansion_brief.docx",
        "content_base64": docx_b64,
    })
    assert up.status_code == 201
    meta = up.json()
    assert meta["extracted_chars"] > 40
    assert meta["supports_gemini_binary"] is False
    asset_id = meta["id"]

    # Create general chat and stream with attached DOCX document (mock Gemini stream)
    cid = owner.post("/api/chat/conversations", json={"title": "Doc Chat"}).json()["id"]

    captured = {}
    def fake_stream(mode, question, context, history, extra_parts=None):
        captured["context"] = context
        captured["extra_parts"] = extra_parts
        yield "Analyzed RT Nagar ticket size INR 240 and Zomato 22% fee."

    with patch("app.chat_api.stream_chat_answer", side_effect=fake_stream):
        r = owner.post(f"/api/chat/conversations/{cid}/stream", json={
            "content": "Summarize this brief.",
            "request_id": str(uuid.uuid4()),
            "attached_asset_ids": [asset_id],
        })
    assert r.status_code == 200
    assert "Zomato 22% fee" in r.text
    docs = captured["context"]["attached_documents"]
    assert len(docs) == 1 and docs[0]["filename"] == "expansion_brief.docx"
    assert "RT Nagar" in docs[0]["extracted_text"] and "22%" in docs[0]["extracted_text"]

    # Cross-user IDOR attempt to attach owner's document MUST fail 404
    other_cid = other.post("/api/chat/conversations", json={"title": "Other Chat"}).json()["id"]
    idor = other.post(f"/api/chat/conversations/{other_cid}/stream", json={
        "content": "Steal doc",
        "request_id": str(uuid.uuid4()),
        "attached_asset_ids": [asset_id],
    })
    assert idor.status_code == 404


def test_pdf_binary_part_attached_for_gemini():
    owner = _user("pdf_owner@stratwise.local", "PDF Owner")
    pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
    up = owner.post("/api/ops/assets", json={
        "asset_type": "document",
        "title": "Sample Deck",
        "filename": "deck.pdf",
        "content_base64": base64.b64encode(pdf_bytes).decode(),
    })
    assert up.status_code == 201
    assert up.json()["supports_gemini_binary"] is True
    asset_id = up.json()["id"]

    cid = owner.post("/api/chat/conversations", json={"title": "PDF Chat"}).json()["id"]
    captured = {}
    def fake_stream(mode, question, context, history, extra_parts=None):
        captured["extra_parts"] = extra_parts
        captured["docs"] = context["attached_documents"]
        yield "Read PDF attachment."

    with patch("app.chat_api.stream_chat_answer", side_effect=fake_stream):
        r = owner.post(f"/api/chat/conversations/{cid}/stream", json={
            "content": "What is in this PDF?",
            "request_id": str(uuid.uuid4()),
            "attached_asset_ids": [asset_id],
        })
    assert r.status_code == 200
    assert captured["docs"][0]["attached_as_binary"] is True
    assert len(captured["extra_parts"]) == 1
    assert captured["extra_parts"][0].inline_data.mime_type == "application/pdf"


def test_txt_and_xlsx_extract_document_text():
    from app.services.document_extract import extract_document_text
    txt = extract_document_text(b"Competitor A charges INR 199.", ".txt", "notes.txt")
    assert "INR 199" in txt["text"] and not txt["supports_gemini_binary"]
    md = extract_document_text(b"# Strategy\n- Grow repeat orders", ".md", "plan.md")
    assert "Grow repeat orders" in md["text"]
