"""Safe multi-format document text extraction for business asset analysis and AI Chat."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

from app.services.data_import_service import parse_tabular_file

MAX_TEXT_CHARS = 24_000
MAX_DOCX_UNCOMPRESSED = 20 * 1024 * 1024  # 20 MB zip-bomb guard

TEXT_EXTS = {".txt", ".md", ".csv", ".json"}
BINARY_GEMINI_MIMES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


def _clip(text: str, limit: int = MAX_TEXT_CHARS) -> tuple[str, bool]:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned, False
    return cleaned[:limit] + "\n\n[Truncated for context window safety]", True


def _extract_docx(raw: bytes) -> str:
    """Safely extract paragraphs and tables from a .docx OOXML archive using python-docx."""
    with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
        total = sum(info.file_size for info in zf.infolist())
        if total > MAX_DOCX_UNCOMPRESSED:
            raise ValueError("DOCX uncompressed content exceeds the 20 MB safety limit.")
        if "word/document.xml" not in zf.namelist():
            raise ValueError("Invalid DOCX file: missing word/document.xml.")

    from docx import Document  # already installed in backend/.venv

    doc = Document(io.BytesIO(raw))
    blocks: list[str] = []
    for p in doc.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        style = (p.style.name or "").lower() if p.style else ""
        if "heading 1" in style:
            blocks.append(f"# {t}")
        elif "heading 2" in style:
            blocks.append(f"## {t}")
        elif "heading 3" in style:
            blocks.append(f"### {t}")
        else:
            blocks.append(t)

    for idx, table in enumerate(doc.tables, start=1):
        rows_out: list[str] = []
        for row in table.rows[:80]:
            cells = [c.text.replace("\n", " ").strip() for c in row.cells]
            if any(cells):
                rows_out.append(" | ".join(cells))
        if rows_out:
            blocks.append(f"\n[Table {idx}]\n" + "\n".join(rows_out))
    return "\n\n".join(blocks)


def _extract_xlsx_text(raw: bytes) -> str:
    """Convert first worksheet of an .xlsx file into readable pipe-delimited rows."""
    sheets, selected, headers, rows = parse_tabular_file(raw, "xlsx")
    lines: list[str] = [f"Sheet: {selected} (Available: {', '.join(sheets)})"]
    if headers:
        lines.append(" | ".join(str(h) for h in headers))
    for r in rows[:120]:
        lines.append(" | ".join(str(c) for c in r))
    if len(rows) > 120:
        lines.append(f"... ({len(rows) - 120} additional rows omitted)")
    return "\n".join(lines)


def extract_document_text(raw: bytes, ext: str, filename: str = "") -> dict[str, Any]:
    """Return extracted text metadata for any supported Stratwise document extension."""
    e = (ext or Path(filename).suffix).lower()

    if e == ".docx":
        try:
            text, truncated = _clip(_extract_docx(raw))
            return {
                "text": text,
                "truncated": truncated,
                "supports_gemini_binary": False,
                "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "note": f"Extracted {len(text):,} characters from DOCX." if text else "DOCX contained no readable text.",
            }
        except Exception as exc:
            return {
                "text": "",
                "truncated": False,
                "supports_gemini_binary": False,
                "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "note": f"Could not extract DOCX text safely: {exc}",
            }

    if e == ".xlsx":
        try:
            text, truncated = _clip(_extract_xlsx_text(raw))
            return {
                "text": text,
                "truncated": truncated,
                "supports_gemini_binary": False,
                "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "note": f"Extracted {len(text):,} characters from XLSX.",
            }
        except Exception as exc:
            return {
                "text": "",
                "truncated": False,
                "supports_gemini_binary": False,
                "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "note": f"Could not extract XLSX text safely: {exc}",
            }

    if e in TEXT_EXTS:
        decoded = raw.decode("utf-8", errors="replace")
        text, truncated = _clip(decoded)
        return {
            "text": text,
            "truncated": truncated,
            "supports_gemini_binary": False,
            "mime_type": "text/plain",
            "note": f"Extracted {len(text):,} characters from {e.upper().lstrip('.')}.",
        }

    if e in BINARY_GEMINI_MIMES:
        mime = BINARY_GEMINI_MIMES[e]
        label = "PDF" if e == ".pdf" else "image"
        return {
            "text": "",
            "truncated": False,
            "supports_gemini_binary": True,
            "mime_type": mime,
            "note": f"Stored {label} securely. Live Gemini Chat reads the {label} bytes directly for analysis.",
        }

    return {
        "text": "",
        "truncated": False,
        "supports_gemini_binary": False,
        "mime_type": "application/octet-stream",
        "note": f"No text extractor registered for '{e}'.",
    }
