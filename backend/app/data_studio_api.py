"""Prompt 05: Data Studio API — safe CSV/XLSX preview, mapping, commit, history & rollback."""
import secrets
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import (
    Business,
    DataImportBatch,
    MarketEntity,
    MarketProduct,
    MarketSignal,
    PerformanceEntry,
    PerformanceKPI,
    PriceObservation,
    RevenueActual,
    RevenueStream,
    SearchInterestObservation,
    User,
    now,
)
from app.services.audit import record_audit_event
from app.services.data_import_service import (
    CATEGORY_FIELDS,
    decode_and_check_file,
    get_storage_root,
    infer_column_types,
    neutralize_csv_cell,
    parse_tabular_file,
    suggest_mapping,
    validate_and_transform_rows,
)

router = APIRouter(prefix="/api/data-studio", tags=["data-studio"])


def _owned_business(business_id: int, db: Session, user: User) -> Business:
    b = db.get(Business, business_id)
    if not b or b.owner_id != user.id:
        raise HTTPException(404, "Business not found")
    return b


class ImportPreviewIn(BaseModel):
    business_id: int = Field(gt=0)
    target_category: str = Field(pattern="^(prices|competitors|products|signals|search_interest|performance|revenue)$")
    filename: str = Field(min_length=1, max_length=240)
    content_base64: str = Field(min_length=1, max_length=9_000_000)
    sheet_name: str | None = Field(default=None, max_length=120)
    column_mapping: dict[str, str] | None = None


class ImportCommitIn(ImportPreviewIn):
    confirm: bool = Field(default=False)
    data_class: str = Field(default="imported", pattern="^(imported|observed|user_supplied|demo)$")


@router.get("/categories")
def import_categories(_user: User = Depends(get_current_user)):
    return {
        key: {"required": cfg["required"], "fields": cfg["fields"]}
        for key, cfg in CATEGORY_FIELDS.items()
    }


def _filter_existing_duplicates(db: Session, user_id: int, business_id: int, target_category: str, valid_rows: list[dict]) -> tuple[list[dict], int]:
    """Skip exact duplicates already saved in prior batches while preserving distinct dates/channels."""
    existing_keys: set[tuple] = set()
    if target_category == "prices":
        for p in db.query(PriceObservation).filter_by(owner_id=user_id, business_id=business_id).all():
            existing_keys.add((p.entity_name.lower(), p.product_name.lower(), p.channel, p.observed_date, round(float(p.price_value), 4)))
        key_fn = lambda r: (r["entity_name"].lower(), r["product_name"].lower(), r["channel"], r["observed_date"], round(float(r["price_value"]), 4))
    elif target_category == "competitors":
        for e in db.query(MarketEntity).filter_by(owner_id=user_id, business_id=business_id).all():
            existing_keys.add((e.name.lower(), e.location.lower()))
        key_fn = lambda r: (r["name"].lower(), r["location"].lower())
    elif target_category == "signals":
        for s in db.query(MarketSignal).filter_by(owner_id=user_id, business_id=business_id).all():
            existing_keys.add((s.title.lower(), (s.source_url or "").lower()))
        key_fn = lambda r: (r["title"].lower(), (r["source_url"] or "").lower())
    elif target_category == "search_interest":
        for s in db.query(SearchInterestObservation).filter_by(owner_id=user_id, business_id=business_id).all():
            existing_keys.add((s.entity_name.lower(), s.period_date, s.geography.lower()))
        key_fn = lambda r: (r["entity_name"].lower(), r["period_date"], r["geography"].lower())
    else:
        return valid_rows, 0

    fresh = []
    skipped = 0
    for rec in valid_rows:
        if key_fn(rec) in existing_keys:
            skipped += 1
        else:
            fresh.append(rec)
    return fresh, skipped


@router.post("/preview")
def preview_import(data: ImportPreviewIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _owned_business(data.business_id, db, current_user)
    try:
        clean_name, file_type, raw = decode_and_check_file(data.filename, data.content_base64)
        sheets, selected_sheet, headers, rows = parse_tabular_file(raw, file_type, data.sheet_name)
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    col_types = infer_column_types(headers, rows)
    mapping = data.column_mapping if data.column_mapping else suggest_mapping(headers, data.target_category)
    valid_rows, issues, dup_count = validate_and_transform_rows(headers, rows, data.target_category, mapping)
    fresh_rows, existing_dup_count = _filter_existing_duplicates(db, current_user.id, data.business_id, data.target_category, valid_rows)
    if existing_dup_count > 0:
        issues.append({"row": 0, "field": "", "severity": "warning", "message": f"{existing_dup_count} row(s) match records already saved for this business and will be skipped on import."})
    error_count = sum(1 for i in issues if i["severity"] == "error")

    return {
        "filename": clean_name,
        "file_type": file_type,
        "sheets": sheets,
        "selected_sheet": selected_sheet,
        "headers": headers,
        "column_types": col_types,
        "suggested_mapping": mapping,
        "required_fields": CATEGORY_FIELDS[data.target_category]["required"],
        "available_fields": CATEGORY_FIELDS[data.target_category]["fields"],
        "total_rows": len(rows),
        "valid_count": len(fresh_rows),
        "error_count": error_count,
        "duplicate_count": dup_count + existing_dup_count,
        "existing_duplicate_count": existing_dup_count,
        "issues": issues[:100],
        "preview_rows": [
            {headers[i]: (r[i] if i < len(r) else "") for i in range(len(headers))}
            for r in rows[:8]
        ],
    }


@router.post("/commit", status_code=201)
def commit_import(data: ImportCommitIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not data.confirm:
        raise HTTPException(422, "Explicit confirmation is required before importing records.")
    b = _owned_business(data.business_id, db, current_user)
    try:
        clean_name, file_type, raw = decode_and_check_file(data.filename, data.content_base64)
        _, selected_sheet, headers, rows = parse_tabular_file(raw, file_type, data.sheet_name)
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    mapping = data.column_mapping if data.column_mapping else suggest_mapping(headers, data.target_category)
    valid_rows, issues, dup_count = validate_and_transform_rows(headers, rows, data.target_category, mapping)
    valid_rows, existing_dup_count = _filter_existing_duplicates(db, current_user.id, b.id, data.target_category, valid_rows)
    dup_count += existing_dup_count
    error_count = sum(1 for i in issues if i["severity"] == "error")
    if not valid_rows:
        raise HTTPException(422, "No new valid rows to import (all rows were invalid or duplicates of existing records).")

    stored_name = f"{secrets.token_hex(16)}.{file_type}"
    dest = get_storage_root("imports") / stored_name
    dest.write_bytes(raw)

    batch = DataImportBatch(
        owner_id=current_user.id,
        business_id=b.id,
        filename=clean_name,
        stored_name=stored_name,
        file_type=file_type,
        target_category=data.target_category,
        sheet_name=selected_sheet,
        row_count=len(rows),
        valid_count=len(valid_rows),
        error_count=error_count,
        duplicate_count=dup_count,
        column_mapping=mapping,
        validation_issues=issues[:100],
        imported_ids={},
        status="committed",
    )
    db.add(batch)
    db.flush()

    ids_by_table: dict[str, list[int]] = {}
    def track(table_name: str, obj_id: int):
        ids_by_table.setdefault(table_name, []).append(obj_id)

    cat = data.target_category
    if cat == "competitors":
        for rec in valid_rows:
            ent = MarketEntity(
                owner_id=current_user.id,
                business_id=b.id,
                name=rec["name"],
                entity_type=rec["entity_type"],
                industry=rec["industry"] or b.industry,
                location=rec["location"] or b.location,
                description=rec["description"],
                website_url=rec["website_url"],
                origin="imported",
                verification_status="source_linked" if rec["website_url"] else "unverified",
                data_class=data.data_class,
                observed_at=rec["observed_at"],
                batch_id=batch.id,
            )
            db.add(ent)
            db.flush()
            track("market_entities", ent.id)
    elif cat == "products":
        ents = {e.name.lower(): e.id for e in db.query(MarketEntity).filter_by(owner_id=current_user.id, business_id=b.id).all()}
        for rec in valid_rows:
            p = MarketProduct(
                owner_id=current_user.id,
                business_id=b.id,
                entity_id=ents.get(rec["entity_name"].lower()),
                name=rec["name"],
                category=rec["category"],
                sku_code=rec["sku_code"],
                description=rec["description"],
                origin="imported",
                source_ref=rec["source_ref"],
                data_class=data.data_class,
                batch_id=batch.id,
            )
            db.add(p)
            db.flush()
            track("market_products", p.id)
    elif cat == "prices":
        ents = {e.name.lower(): e.id for e in db.query(MarketEntity).filter_by(owner_id=current_user.id, business_id=b.id).all()}
        for rec in valid_rows:
            pr = PriceObservation(
                owner_id=current_user.id,
                business_id=b.id,
                entity_id=ents.get(rec["entity_name"].lower()),
                entity_name=rec["entity_name"],
                product_name=rec["product_name"],
                category=rec["category"],
                channel=rec["channel"],
                currency=rec["currency"],
                price_value=rec["price_value"],
                price_type=rec["price_type"],
                geography=rec["geography"] or b.location,
                observed_date=rec["observed_date"],
                source_type="imported",
                source_title=rec["source_title"] or f"Imported: {clean_name}",
                source_url=rec["source_url"],
                verification_status="source_linked" if rec["source_url"] else "unverified",
                data_class=data.data_class,
                notes=rec["notes"],
                batch_id=batch.id,
            )
            db.add(pr)
            db.flush()
            track("price_observations", pr.id)
    elif cat == "signals":
        for rec in valid_rows:
            sig = MarketSignal(
                owner_id=current_user.id,
                business_id=b.id,
                signal_type=rec["signal_type"],
                title=rec["title"],
                summary=rec["summary"],
                geography=rec["geography"] or b.location,
                observed_date=rec["observed_date"],
                published_date=rec["published_date"],
                source_title=rec["source_title"] or f"Imported: {clean_name}",
                source_url=rec["source_url"],
                freshness_status="dated" if rec["published_date"] else "publication_date_unavailable",
                verification_status="source_linked" if rec["source_url"] else "unverified",
                data_class=data.data_class,
                batch_id=batch.id,
            )
            db.add(sig)
            db.flush()
            track("market_signals", sig.id)
    elif cat == "search_interest":
        for rec in valid_rows:
            si = SearchInterestObservation(
                owner_id=current_user.id,
                business_id=b.id,
                entity_name=rec["entity_name"],
                provider=rec["provider"],
                query=rec["query"],
                geography=rec["geography"] or b.location,
                period_date=rec["period_date"],
                interest_index=rec["interest_index"],
                source_ref=rec["source_ref"] or f"Imported: {clean_name}",
                data_class=data.data_class,
                batch_id=batch.id,
            )
            db.add(si)
            db.flush()
            track("search_interest_observations", si.id)
    elif cat == "performance":
        kpi_map = {k.name.lower(): k for k in db.query(PerformanceKPI).filter_by(owner_id=current_user.id, business_id=b.id).all()}
        for rec in valid_rows:
            k_key = rec["kpi_name"].lower()
            kpi = kpi_map.get(k_key)
            if not kpi:
                kpi = PerformanceKPI(
                    owner_id=current_user.id,
                    business_id=b.id,
                    name=rec["kpi_name"],
                    unit=rec["unit"],
                    period_type="monthly",
                )
                db.add(kpi)
                db.flush()
                kpi_map[k_key] = kpi
            ent = PerformanceEntry(
                owner_id=current_user.id,
                business_id=b.id,
                kpi_id=kpi.id,
                period_date=rec["period_date"],
                value=rec["value"],
                data_class=rec["data_class"],
                source_note=rec["source_note"] or f"Imported: {clean_name}",
                batch_id=batch.id,
            )
            db.add(ent)
            db.flush()
            track("performance_entries", ent.id)
    else:  # revenue
        st_map = {s.name.lower(): s for s in db.query(RevenueStream).filter_by(owner_id=current_user.id, business_id=b.id).all()}
        for rec in valid_rows:
            s_key = rec["stream_name"].lower()
            st = st_map.get(s_key)
            if not st:
                st = RevenueStream(
                    owner_id=current_user.id,
                    business_id=b.id,
                    name=rec["stream_name"],
                    currency=rec["currency"],
                )
                db.add(st)
                db.flush()
                st_map[s_key] = st
            rv = RevenueActual(
                owner_id=current_user.id,
                business_id=b.id,
                stream_id=st.id,
                period_date=rec["period_date"],
                units=rec["units"],
                gross_revenue=rec["gross_revenue"],
                variable_costs=rec["variable_costs"],
                fixed_costs=rec["fixed_costs"],
                currency=rec["currency"],
                data_class=rec["data_class"],
                source_note=rec["source_note"] or f"Imported: {clean_name}",
                batch_id=batch.id,
            )
            db.add(rv)
            db.flush()
            track("revenue_actuals", rv.id)

    batch.imported_ids = ids_by_table
    record_audit_event(
        db,
        "data_studio.imported",
        f"Imported {len(valid_rows)} {cat} rows from '{clean_name}' into '{b.name}'",
        current_user,
        "data_import_batch",
        batch.id,
        {"category": cat, "valid_count": len(valid_rows), "error_count": error_count},
    )
    db.commit()
    db.refresh(batch)
    return {
        "batch_id": batch.id,
        "filename": batch.filename,
        "target_category": batch.target_category,
        "imported_count": batch.valid_count,
        "error_count": batch.error_count,
        "duplicate_count": batch.duplicate_count,
        "status": batch.status,
    }


@router.get("/batches")
def list_batches(business_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    q = db.query(DataImportBatch).filter(DataImportBatch.owner_id == current_user.id)
    if business_id is not None:
        _owned_business(business_id, db, current_user)
        q = q.filter(DataImportBatch.business_id == business_id)
    rows = q.order_by(DataImportBatch.id.desc()).all()
    return [
        {
            "id": r.id,
            "business_id": r.business_id,
            "filename": r.filename,
            "file_type": r.file_type,
            "target_category": r.target_category,
            "sheet_name": r.sheet_name,
            "row_count": r.row_count,
            "valid_count": r.valid_count,
            "error_count": r.error_count,
            "duplicate_count": r.duplicate_count,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
            "rolled_back_at": r.rolled_back_at.isoformat() if r.rolled_back_at else None,
        }
        for r in rows
    ]


@router.post("/batches/{batch_id}/rollback")
def rollback_batch(batch_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    batch = db.get(DataImportBatch, batch_id)
    if not batch or batch.owner_id != current_user.id:
        raise HTTPException(404, "Import batch not found")
    if batch.status == "rolled_back":
        return {"id": batch.id, "status": "rolled_back", "deleted_count": 0}
    model_map = {
        "market_entities": MarketEntity,
        "market_products": MarketProduct,
        "price_observations": PriceObservation,
        "market_signals": MarketSignal,
        "search_interest_observations": SearchInterestObservation,
        "performance_entries": PerformanceEntry,
        "revenue_actuals": RevenueActual,
    }
    deleted = 0
    for table_name, ids in (batch.imported_ids or {}).items():
        model = model_map.get(table_name)
        if model and ids:
            deleted += db.query(model).filter(model.owner_id == current_user.id, model.id.in_(ids)).delete(synchronize_session=False)
    batch.status = "rolled_back"
    batch.rolled_back_at = now()
    record_audit_event(db, "data_studio.rollback", f"Rolled back import batch #{batch.id} ({deleted} records removed)", current_user, "data_import_batch", batch.id)
    db.commit()
    return {"id": batch.id, "status": batch.status, "deleted_count": deleted}


@router.get("/batches/{batch_id}/download")
def download_batch_file(batch_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    batch = db.get(DataImportBatch, batch_id)
    if not batch or batch.owner_id != current_user.id:
        raise HTTPException(404, "Import batch not found")
    # Strict path resolution against storage root (prevents path traversal)
    root = get_storage_root("imports").resolve()
    target = (root / Path(batch.stored_name).name).resolve()
    if root not in target.parents or not target.exists():
        raise HTTPException(404, "Stored import file not found")
    mime = "text/csv; charset=utf-8" if batch.file_type == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        content=target.read_bytes(),
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{batch.filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/export/prices-csv")
def export_prices_csv(business_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Safe formula-neutralized CSV export of observed price records."""
    import csv as _csv
    import io as _io
    b = _owned_business(business_id, db, current_user)
    rows = db.query(PriceObservation).filter_by(owner_id=current_user.id, business_id=b.id).order_by(PriceObservation.observed_date.desc()).all()
    buf = _io.StringIO()
    w = _csv.writer(buf)
    w.writerow(["entity_name", "product_name", "category", "channel", "currency", "price_value", "observed_date", "data_class", "source_url"])
    for r in rows:
        w.writerow([
            neutralize_csv_cell(r.entity_name),
            neutralize_csv_cell(r.product_name),
            neutralize_csv_cell(r.category),
            neutralize_csv_cell(r.channel),
            neutralize_csv_cell(r.currency),
            r.price_value,
            r.observed_date,
            neutralize_csv_cell(r.data_class),
            neutralize_csv_cell(r.source_url),
        ])
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="stratwise-prices-{b.id}.csv"', "X-Content-Type-Options": "nosniff"},
    )
