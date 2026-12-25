"""Pure-Python safe CSV and OOXML (.xlsx) parser, validator, and formula sanitizer.

Zero external dependencies: uses stdlib csv, zipfile, and xml.etree.ElementTree with
strict size, row, column, and XML entity safeguards.
"""
from __future__ import annotations

import base64
import csv
import io
import os
import re
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_ROWS = 5000
MAX_COLS = 60
MAX_UNCOMPRESSED_XLSX = 20 * 1024 * 1024  # 20 MB zip-bomb guard
ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
VALID_CURRENCIES = {"INR", "USD", "EUR", "GBP", "AED", "SGD"}
VALID_CHANNELS = {
    "in_store",
    "first_party_app",
    "zomato",
    "swiggy",
    "amazon",
    "flipkart",
    "wholesale",
    "other",
}
VALID_ENTITY_TYPES = {
    "direct",
    "indirect",
    "substitute",
    "benchmark",
    "channel",
    "platform",
    "supplier",
    "partner",
}

CHANNEL_ALIASES = {
    "in store": "in_store",
    "instore": "in_store",
    "store": "in_store",
    "dine in": "in_store",
    "dine-in": "in_store",
    "walk-in": "in_store",
    "offline": "in_store",
    "app": "first_party_app",
    "own app": "first_party_app",
    "first party app": "first_party_app",
    "website": "first_party_app",
    "web": "first_party_app",
    "zomato": "zomato",
    "swiggy": "swiggy",
    "amazon": "amazon",
    "flipkart": "flipkart",
    "wholesale": "wholesale",
    "b2b": "wholesale",
}

CATEGORY_FIELDS: dict[str, dict[str, Any]] = {
    "prices": {
        "required": ["product_name", "price_value", "observed_date"],
        "fields": [
            "entity_name",
            "product_name",
            "category",
            "channel",
            "currency",
            "price_value",
            "price_type",
            "geography",
            "observed_date",
            "source_url",
            "source_title",
            "notes",
        ],
        "hints": {
            "entity_name": ["competitor", "brand", "company", "restaurant", "vendor", "entity", "merchant"],
            "product_name": ["product", "item", "menu", "sku", "dish", "title", "name"],
            "category": ["category", "type", "segment", "group"],
            "channel": ["channel", "platform", "marketplace", "source_channel", "app"],
            "currency": ["currency", "curr", "ccy"],
            "price_value": ["price", "mrp", "cost", "amount", "rate", "inr", "usd"],
            "price_type": ["price_type", "pricing_type", "tier"],
            "geography": ["geography", "location", "city", "area", "region", "neighborhood"],
            "observed_date": ["observed_date", "date", "observed", "as_of", "day", "timestamp"],
            "source_url": ["url", "link", "source_url"],
            "source_title": ["source", "source_title", "publisher"],
            "notes": ["notes", "note", "comment", "remarks"],
        },
    },
    "competitors": {
        "required": ["name"],
        "fields": ["name", "entity_type", "industry", "location", "description", "website_url", "observed_at"],
        "hints": {
            "name": ["name", "competitor", "company", "brand", "entity"],
            "entity_type": ["entity_type", "type", "class", "classification", "relation"],
            "industry": ["industry", "sector", "category"],
            "location": ["location", "city", "area", "geography", "address"],
            "description": ["description", "notes", "summary", "positioning"],
            "website_url": ["website", "url", "link", "domain"],
            "observed_at": ["observed", "date", "updated"],
        },
    },
    "products": {
        "required": ["name"],
        "fields": ["entity_name", "name", "category", "sku_code", "description", "source_ref"],
        "hints": {
            "entity_name": ["brand", "competitor", "company", "entity"],
            "name": ["product", "item", "dish", "menu", "name", "title"],
            "category": ["category", "group", "type"],
            "sku_code": ["sku", "code", "id"],
            "description": ["description", "details", "notes"],
            "source_ref": ["source", "url", "link", "ref"],
        },
    },
    "signals": {
        "required": ["title"],
        "fields": ["title", "signal_type", "summary", "geography", "observed_date", "published_date", "source_title", "source_url"],
        "hints": {
            "title": ["title", "headline", "signal", "event", "name"],
            "signal_type": ["type", "signal_type", "category"],
            "summary": ["summary", "description", "details", "content"],
            "geography": ["geography", "location", "city", "region"],
            "observed_date": ["observed_date", "observed"],
            "published_date": ["published_date", "published", "pub_date", "date"],
            "source_title": ["source", "source_title", "publisher"],
            "source_url": ["url", "link", "source_url"],
        },
    },
    "search_interest": {
        "required": ["entity_name", "period_date", "interest_index"],
        "fields": ["entity_name", "query", "provider", "geography", "period_date", "interest_index", "source_ref"],
        "hints": {
            "entity_name": ["entity", "brand", "competitor", "term", "keyword", "name"],
            "query": ["query", "keyword", "search_term"],
            "provider": ["provider", "source"],
            "geography": ["geography", "region", "location", "country", "city"],
            "period_date": ["date", "week", "month", "period", "period_date"],
            "interest_index": ["interest", "index", "score", "value", "trends"],
            "source_ref": ["source_ref", "url", "file", "source"],
        },
    },
    "performance": {
        "required": ["period_date", "value"],
        "fields": ["kpi_name", "unit", "period_date", "value", "data_class", "source_note"],
        "hints": {
            "kpi_name": ["kpi", "metric", "name", "indicator"],
            "unit": ["unit", "uom"],
            "period_date": ["date", "period", "month", "week", "period_date"],
            "value": ["value", "actual", "amount", "count", "score"],
            "data_class": ["data_class", "type", "status"],
            "source_note": ["source", "note", "notes"],
        },
    },
    "revenue": {
        "required": ["period_date", "gross_revenue"],
        "fields": ["stream_name", "period_date", "units", "gross_revenue", "variable_costs", "fixed_costs", "currency", "data_class", "source_note"],
        "hints": {
            "stream_name": ["stream", "channel", "product", "line", "name"],
            "period_date": ["date", "period", "month", "week", "period_date"],
            "units": ["units", "orders", "quantity", "qty", "volume"],
            "gross_revenue": ["revenue", "sales", "gross_revenue", "income", "total"],
            "variable_costs": ["variable_cost", "variable_costs", "cogs", "direct_cost"],
            "fixed_costs": ["fixed_cost", "fixed_costs", "overhead", "opex"],
            "currency": ["currency", "curr", "ccy"],
            "data_class": ["data_class", "type", "kind"],
            "source_note": ["source", "note", "notes"],
        },
    },
}


def sanitize_filename(name: str) -> str:
    base = Path(str(name or "upload")).name
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return (base or "upload")[:160]


def neutralize_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection when exporting untrusted cell values."""
    text = "" if value is None else str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return "'" + text
    return text


def get_storage_root(subdir: str = "imports") -> Path:
    from app.config import settings
    base = Path(settings.storage_dir).resolve() if settings.storage_dir.strip() else Path(__file__).resolve().parent.parent.parent / "storage"
    root = base / subdir
    root.mkdir(parents=True, exist_ok=True)
    return root


def decode_and_check_file(filename: str, content_base64: str) -> tuple[str, str, bytes]:
    clean_name = sanitize_filename(filename)
    ext = Path(clean_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file format '{ext or 'unknown'}'. Upload a .csv or .xlsx file.")
    try:
        raw = base64.b64decode(content_base64, validate=True)
    except Exception:
        raise ValueError("Invalid base64 file payload.")
    if not raw:
        raise ValueError("Uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError(f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
    if ext == ".xlsx":
        if not raw.startswith(b"PK\x03\x04"):
            raise ValueError("File extension is .xlsx, but file content is not a valid ZIP/OOXML workbook.")
    else:
        if raw.startswith(b"PK\x03\x04") or raw.startswith(b"\xd0\xcf\x11\xe0"):
            raise ValueError("Binary spreadsheet uploaded with a .csv extension. Upload as .xlsx or export as UTF-8 CSV.")
        if b"\x00" in raw[:4096]:
            raise ValueError("CSV file contains binary NUL bytes and cannot be parsed safely.")
    return clean_name, ext.lstrip("."), raw


def _parse_csv_bytes(raw: bytes) -> tuple[list[str], list[list[str]]]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Unable to decode CSV text encoding. Export as UTF-8 CSV.")
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect=dialect)
    rows: list[list[str]] = []
    for idx, row in enumerate(reader):
        if idx > MAX_ROWS + 1:
            raise ValueError(f"CSV exceeds the {MAX_ROWS} data row limit.")
        if len(row) > MAX_COLS:
            raise ValueError(f"CSV exceeds the {MAX_COLS} column limit.")
        if any(cell.strip() for cell in row):
            rows.append([c.strip() for c in row])
    if not rows:
        raise ValueError("CSV file contains no readable rows.")
    headers = [h or f"column_{i + 1}" for i, h in enumerate(rows[0])]
    data_rows = rows[1:]
    return headers, data_rows


def _col_letter_to_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _excel_serial_to_iso(serial: float) -> str | None:
    try:
        if 1 <= serial <= 80000:
            base = date(1899, 12, 30)
            return (base + timedelta(days=int(round(serial)))).isoformat()
    except Exception:
        return None
    return None


def _safe_xml_from_bytes(xml_bytes: bytes) -> ET.Element:
    lowered = xml_bytes[:4096].lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise ValueError("Unsafe XML declaration detected inside workbook.")
    return ET.fromstring(xml_bytes)


def list_xlsx_sheets(raw: bytes) -> list[tuple[str, str]]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw), "r")
    except zipfile.BadZipFile:
        raise ValueError("Malformed .xlsx archive.")
    with zf:
        total_uncompressed = sum(info.file_size for info in zf.infolist())
        if total_uncompressed > MAX_UNCOMPRESSED_XLSX:
            raise ValueError("Workbook expands beyond safe decompression limits.")
        names = set(zf.namelist())
        if "xl/workbook.xml" not in names:
            raise ValueError("Malformed .xlsx workbook: missing xl/workbook.xml.")
        wb_root = _safe_xml_from_bytes(zf.read("xl/workbook.xml"))
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
        rels: dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in names:
            rel_root = _safe_xml_from_bytes(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rel_root:
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "").lstrip("/")
                if not target.startswith("xl/"):
                    target = "xl/" + target
                if rid and target in names:
                    rels[rid] = target
        sheets: list[tuple[str, str]] = []
        for idx, sh in enumerate(wb_root.findall(".//m:sheet", ns)):
            title = sh.attrib.get("name") or f"Sheet{idx + 1}"
            rid = sh.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id", "")
            path = rels.get(rid) or f"xl/worksheets/sheet{idx + 1}.xml"
            if path in names:
                sheets.append((title, path))
        if not sheets:
            raise ValueError("Workbook contains no readable worksheets.")
        return sheets


def _parse_xlsx_sheet(raw: bytes, sheet_name: str | None = None) -> tuple[list[str], str, list[str], list[list[str]]]:
    sheets = list_xlsx_sheets(raw)
    sheet_names = [s[0] for s in sheets]
    chosen_name, chosen_path = sheets[0]
    if sheet_name:
        for nm, pth in sheets:
            if nm == sheet_name:
                chosen_name, chosen_path = nm, pth
                break
    with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = _safe_xml_from_bytes(zf.read("xl/sharedStrings.xml"))
            ns_m = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            for si in ss_root.findall(f"{ns_m}si"):
                parts = [t.text or "" for t in si.iter(f"{ns_m}t")]
                shared.append("".join(parts))
        ws_root = _safe_xml_from_bytes(zf.read(chosen_path))
        ns_m = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        parsed_rows: list[list[str]] = []
        max_col_seen = 0
        for r_idx, row_el in enumerate(ws_root.iter(f"{ns_m}row")):
            if r_idx > MAX_ROWS + 1:
                raise ValueError(f"Worksheet exceeds the {MAX_ROWS} row limit.")
            row_map: dict[int, str] = {}
            for c_el in row_el.findall(f"{ns_m}c"):
                ref = c_el.attrib.get("r", "")
                c_idx = _col_letter_to_index(ref) if ref else len(row_map)
                if c_idx >= MAX_COLS:
                    raise ValueError(f"Worksheet exceeds the {MAX_COLS} column limit.")
                c_type = c_el.attrib.get("t", "")
                # Deliberately ignore <f> formulas and treat cached <v> or inline <is> strictly as plain text.
                val_text = ""
                if c_type == "inlineStr":
                    val_text = "".join(t.text or "" for t in c_el.iter(f"{ns_m}t"))
                else:
                    v_el = c_el.find(f"{ns_m}v")
                    raw_val = (v_el.text or "").strip() if v_el is not None else ""
                    if c_type == "s" and raw_val.isdigit():
                        s_idx = int(raw_val)
                        val_text = shared[s_idx] if 0 <= s_idx < len(shared) else ""
                    elif c_type == "b":
                        val_text = "true" if raw_val == "1" else "false"
                    else:
                        val_text = raw_val
                row_map[c_idx] = val_text.strip()
                if c_idx + 1 > max_col_seen:
                    max_col_seen = c_idx + 1
            if row_map and any(v for v in row_map.values()):
                parsed_rows.append([row_map.get(i, "") for i in range(max_col_seen)])
        if not parsed_rows:
            raise ValueError(f"Worksheet '{chosen_name}' is empty.")
        headers = [
            (parsed_rows[0][i] if i < len(parsed_rows[0]) else "") or f"column_{i + 1}"
            for i in range(max_col_seen)
        ]
        data_rows = [
            row + [""] * (max_col_seen - len(row))
            for row in parsed_rows[1:]
        ]
        return sheet_names, chosen_name, headers, data_rows


def parse_tabular_file(raw: bytes, file_type: str, sheet_name: str | None = None) -> tuple[list[str], str, list[str], list[list[str]]]:
    if file_type == "csv":
        headers, rows = _parse_csv_bytes(raw)
        return ["CSV"], "CSV", headers, rows
    if file_type == "xlsx":
        return _parse_xlsx_sheet(raw, sheet_name)
    raise ValueError(f"Unsupported file type: {file_type}")


def infer_column_types(headers: list[str], rows: list[list[str]]) -> dict[str, str]:
    sample = rows[:60]
    types: dict[str, str] = {}
    for col_i, h in enumerate(headers):
        vals = [r[col_i].strip() for r in sample if col_i < len(r) and r[col_i].strip()]
        if not vals:
            types[h] = "empty"
            continue
        num_ok = sum(1 for v in vals if _parse_number(v) is not None)
        explicit_date_ok = sum(
            1 for v in vals
            if not re.fullmatch(r"\d+(\.\d+)?", v) and _parse_date(v) is not None
        )
        serial_date_hint = any(tok in h.lower() for tok in ("date", "period", "month", "observed", "published", "timestamp"))
        serial_date_ok = sum(
            1 for v in vals
            if re.fullmatch(r"\d+(\.\d+)?", v) and 30000 <= float(v) <= 65000
        )
        if explicit_date_ok >= max(1, int(len(vals) * 0.7)):
            types[h] = "date"
        elif serial_date_hint and serial_date_ok >= max(1, int(len(vals) * 0.7)):
            types[h] = "date"
        elif num_ok >= max(1, int(len(vals) * 0.75)):
            types[h] = "number"
        else:
            types[h] = "text"
    return types


def suggest_mapping(headers: list[str], target_category: str) -> dict[str, str]:
    cfg = CATEGORY_FIELDS.get(target_category)
    if not cfg:
        return {}
    mapping: dict[str, str] = {}
    used_headers: set[str] = set()
    norm_headers = [(h, re.sub(r"[^a-z0-9]+", " ", h.lower()).strip()) for h in headers]
    for field in cfg["fields"]:
        hints = [re.sub(r"[^a-z0-9]+", " ", x.lower()).strip() for x in cfg["hints"].get(field, [field])]
        matched = None
        for h, nh in norm_headers:
            if h in used_headers:
                continue
            if nh == field.replace("_", " ") or nh in hints:
                matched = h
                break
        if not matched:
            for h, nh in norm_headers:
                if h in used_headers:
                    continue
                if any(hint in nh for hint in hints):
                    matched = h
                    break
        if matched:
            mapping[field] = matched
            used_headers.add(matched)
    return mapping


def _parse_number(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    cleaned = re.sub(r"[₹$,\s]|INR|USD|EUR|GBP|AED|SGD", "", s, flags=re.IGNORECASE)
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    try:
        val = float(cleaned)
        if val != val or val in (float("inf"), float("-inf")):
            return None
        return val
    except ValueError:
        return None


def _parse_date(raw: Any) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return _excel_serial_to_iso(float(s))
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%d %b %Y", "%b %Y"):
        try:
            return datetime.strptime(s[:19], fmt).date().isoformat()
        except ValueError:
            continue
    try:
        return date.fromisoformat(s[:10]).isoformat()
    except ValueError:
        return None


def _safe_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    try:
        p = urlsplit(s)
        if p.scheme.lower() in {"http", "https"} and p.hostname:
            return s[:1000]
    except Exception:
        return ""
    return ""


def normalize_channel(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip().lower())
    if s in VALID_CHANNELS:
        return s
    return CHANNEL_ALIASES.get(s, "other" if s else "in_store")


def validate_and_transform_rows(
    headers: list[str],
    rows: list[list[str]],
    target_category: str,
    mapping: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """Validate rows deterministically without silently discarding issues."""
    if target_category not in CATEGORY_FIELDS:
        raise ValueError(f"Unknown import target category: {target_category}")
    cfg = CATEGORY_FIELDS[target_category]
    col_idx = {h: i for i, h in enumerate(headers)}
    valid: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    seen_keys: set[tuple] = set()
    dup_count = 0

    for missing in cfg["required"]:
        if not mapping.get(missing) or mapping[missing] not in col_idx:
            issues.append({"row": 0, "field": missing, "severity": "error", "message": f"Required field '{missing}' is not mapped to a column."})
    if issues:
        return valid, issues, dup_count

    for r_i, row in enumerate(rows, start=2):
        def get_val(field: str) -> str:
            h = mapping.get(field)
            if not h or h not in col_idx:
                return ""
            idx = col_idx[h]
            val = row[idx].strip() if idx < len(row) else ""
            # Neutralize untrusted spreadsheet formulas so nothing is executed
            if val.startswith(("=CMD|", "=HYPERLINK(", "+CMD|", "@SUM(")):
                return "'" + val
            return val

        row_errors: list[str] = []
        rec: dict[str, Any] = {}

        if target_category == "prices":
            pname = get_val("product_name")
            if not pname:
                row_errors.append("Missing product_name")
            pnum = _parse_number(get_val("price_value"))
            if pnum is None or pnum <= 0:
                row_errors.append(f"Invalid price_value '{get_val('price_value')}' (must be > 0)")
            odate = _parse_date(get_val("observed_date"))
            if not odate:
                row_errors.append(f"Invalid observed_date '{get_val('observed_date')}'")
            curr = (get_val("currency") or "INR").upper()
            if curr not in VALID_CURRENCIES:
                row_errors.append(f"Unsupported currency '{curr}'")
            chan = normalize_channel(get_val("channel"))
            url = _safe_url(get_val("source_url"))
            if get_val("source_url") and not url:
                issues.append({"row": r_i, "field": "source_url", "severity": "warning", "message": "Ignored non-HTTP(S) URL."})
            rec = {
                "entity_name": get_val("entity_name")[:180],
                "product_name": pname[:200],
                "category": get_val("category")[:120],
                "channel": chan,
                "currency": curr,
                "price_value": round(pnum, 4) if pnum is not None else 0,
                "price_type": (get_val("price_type") or "listed").lower()[:24],
                "geography": get_val("geography")[:160],
                "observed_date": odate or "",
                "source_url": url,
                "source_title": get_val("source_title")[:300],
                "notes": get_val("notes")[:1000],
            }
            dedup_key = (rec["entity_name"].lower(), rec["product_name"].lower(), rec["channel"], rec["observed_date"], rec["price_value"])

        elif target_category == "competitors":
            name = get_val("name")
            if not name:
                row_errors.append("Missing competitor name")
            etype = (get_val("entity_type") or "direct").lower()
            if etype not in VALID_ENTITY_TYPES:
                issues.append({"row": r_i, "field": "entity_type", "severity": "warning", "message": f"Unknown type '{etype}', defaulted to 'indirect'."})
                etype = "indirect"
            rec = {
                "name": name[:180],
                "entity_type": etype,
                "industry": get_val("industry")[:120],
                "location": get_val("location")[:180],
                "description": get_val("description")[:1000],
                "website_url": _safe_url(get_val("website_url")),
                "observed_at": _parse_date(get_val("observed_at")) or get_val("observed_at")[:32],
            }
            dedup_key = (rec["name"].lower(), rec["location"].lower())

        elif target_category == "products":
            name = get_val("name")
            if not name:
                row_errors.append("Missing product name")
            rec = {
                "entity_name": get_val("entity_name")[:180],
                "name": name[:200],
                "category": get_val("category")[:120],
                "sku_code": get_val("sku_code")[:80],
                "description": get_val("description")[:1000],
                "source_ref": _safe_url(get_val("source_ref")) or get_val("source_ref")[:240],
            }
            dedup_key = (rec["entity_name"].lower(), rec["name"].lower(), rec["category"].lower())

        elif target_category == "signals":
            title = get_val("title")
            if not title:
                row_errors.append("Missing signal title")
            pub = _parse_date(get_val("published_date")) if get_val("published_date") else None
            obs = _parse_date(get_val("observed_date")) or ""
            rec = {
                "title": title[:300],
                "signal_type": (get_val("signal_type") or "news").lower()[:32],
                "summary": get_val("summary")[:1500],
                "geography": get_val("geography")[:160],
                "observed_date": obs,
                "published_date": pub,
                "source_title": get_val("source_title")[:300],
                "source_url": _safe_url(get_val("source_url")),
            }
            dedup_key = (rec["title"].lower(), rec["source_url"].lower())

        elif target_category == "search_interest":
            ename = get_val("entity_name")
            if not ename:
                row_errors.append("Missing entity_name")
            pdate = _parse_date(get_val("period_date"))
            if not pdate:
                row_errors.append(f"Invalid period_date '{get_val('period_date')}'")
            idx_val = _parse_number(get_val("interest_index"))
            if idx_val is None or idx_val < 0 or idx_val > 100:
                row_errors.append(f"Invalid interest_index '{get_val('interest_index')}' (expected 0-100 relative index)")
            rec = {
                "entity_name": ename[:180],
                "query": (get_val("query") or ename)[:200],
                "provider": (get_val("provider") or "user_import")[:80],
                "geography": get_val("geography")[:160],
                "period_date": pdate or "",
                "interest_index": round(idx_val, 3) if idx_val is not None else 0,
                "source_ref": get_val("source_ref")[:240],
            }
            dedup_key = (rec["entity_name"].lower(), rec["period_date"], rec["geography"].lower())

        elif target_category == "performance":
            pdate = _parse_date(get_val("period_date"))
            if not pdate:
                row_errors.append(f"Invalid period_date '{get_val('period_date')}'")
            val = _parse_number(get_val("value"))
            if val is None:
                row_errors.append(f"Invalid numeric value '{get_val('value')}'")
            dclass = (get_val("data_class") or "imported").lower()
            if dclass not in {"actual", "calculated", "projected", "demo", "imported"}:
                dclass = "imported"
            rec = {
                "kpi_name": (get_val("kpi_name") or "Imported KPI")[:160],
                "unit": (get_val("unit") or "count")[:40],
                "period_date": pdate or "",
                "value": round(val, 4) if val is not None else 0,
                "data_class": dclass,
                "source_note": get_val("source_note")[:240],
            }
            dedup_key = (rec["kpi_name"].lower(), rec["period_date"])

        else:  # revenue
            pdate = _parse_date(get_val("period_date"))
            if not pdate:
                row_errors.append(f"Invalid period_date '{get_val('period_date')}'")
            rev = _parse_number(get_val("gross_revenue"))
            if rev is None or rev < 0:
                row_errors.append(f"Invalid gross_revenue '{get_val('gross_revenue')}' (must be >= 0)")
            units = _parse_number(get_val("units")) if get_val("units") else None
            var_c = _parse_number(get_val("variable_costs")) if get_val("variable_costs") else None
            fix_c = _parse_number(get_val("fixed_costs")) if get_val("fixed_costs") else None
            curr = (get_val("currency") or "INR").upper()
            if curr not in VALID_CURRENCIES:
                row_errors.append(f"Unsupported currency '{curr}'")
            dclass = (get_val("data_class") or "imported").lower()
            if dclass not in {"actual", "estimated", "forecast", "imported", "demo"}:
                dclass = "imported"
            rec = {
                "stream_name": (get_val("stream_name") or "General revenue")[:160],
                "period_date": pdate or "",
                "units": round(units, 2) if units is not None else None,
                "gross_revenue": round(rev, 2) if rev is not None else 0,
                "variable_costs": round(var_c, 2) if var_c is not None else None,
                "fixed_costs": round(fix_c, 2) if fix_c is not None else None,
                "currency": curr,
                "data_class": dclass,
                "source_note": get_val("source_note")[:240],
            }
            dedup_key = (rec["stream_name"].lower(), rec["period_date"], rec["currency"])

        if row_errors:
            issues.append({"row": r_i, "field": "", "severity": "error", "message": "; ".join(row_errors)})
            continue

        if dedup_key in seen_keys:
            dup_count += 1
            issues.append({"row": r_i, "field": "", "severity": "warning", "message": "Duplicate candidate within uploaded file (same entity/date/value); skipped to preserve clean history."})
            continue
        seen_keys.add(dedup_key)
        valid.append(rec)

    return valid, issues, dup_count
