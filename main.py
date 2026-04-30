"""
main.py — India Medicine API
=============================
Endpoints:
  GET /                          → welcome + docs link
  GET /health                    → health check
  GET /stats                     → dataset statistics
  GET /search?q=...              → full-text search
  GET /medicine/{id}             → single medicine detail
  GET /salt/{salt_name}          → all brands for a salt
  GET /substitute/{product_name} → generic substitutes
  GET /category                  → list all categories
  GET /category/{name}           → medicines in a category
  GET /dosage-forms              → list all dosage forms

Run locally:
  uvicorn main:app --reload --port 8000

Deploy to Railway:
  railway up
"""

import math
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Query, Path, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from database import build_database, get_conn, get_stats
from models import (
    Medicine, MedicineSlim, PaginatedResponse,
    SubstituteResponse, StatsResponse,
    CategoryListResponse, ErrorResponse
)

# ─────────────────────────────────────────────
# Startup / shutdown
# ─────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    build_database()                    # no-op if DB already exists
    app.state.conn = get_conn()
    print("[API] Ready.")
    yield
    app.state.conn.close()


# ─────────────────────────────────────────────
# App
# ─────────────────────────────────────────────

app = FastAPI(
    title="India Medicine API",
    description=(
        "Search 149,413 Indian medicines by name, salt, or therapeutic category. "
        "Includes structured salt composition, dosage forms, mechanism of action, "
        "expert advice, and generic substitute lookup."
    ),
    version="1.0.0",
    contact={"name": "miqbal303", "url": "https://miqbal303.gumroad.com"},
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def db(request: Request) -> sqlite3.Connection:
    return request.app.state.conn


def row_to_slim(row: sqlite3.Row) -> MedicineSlim:
    d = dict(row)
    return MedicineSlim(
        id=d.get("id", 0),
        product_name=d.get("product_name", ""),
        salt_composition=d.get("salt_composition", ""),
        dosage_form=d.get("dosage_form", ""),
        therapeutic_category=d.get("therapeutic_category", ""),
        prescription_required=str(d.get("prescription_required", "")),
        salt_1_name=d.get("salt_1_name") or None,
        salt_1_dose=str(d.get("salt_1_dose")) if d.get("salt_1_dose") else None,
        salt_1_unit=d.get("salt_1_unit") or None,
        is_combination=bool(d.get("is_combination")),
        salt_count=int(d["salt_count"]) if d.get("salt_count") not in (None, "") else None,
        image_url=d.get("image_url") or None,
        image_status=d.get("image_status") or None,
        row_quality_score=int(d["row_quality_score"]) if d.get("row_quality_score") not in (None, "") else None,
    )


def row_to_full(row: sqlite3.Row) -> Medicine:
    d = dict(row)
    return Medicine(
        id=d.get("id", 0),
        product_name=d.get("product_name", ""),
        salt_composition=d.get("salt_composition", ""),
        dosage_form=d.get("dosage_form", ""),
        therapeutic_category=d.get("therapeutic_category", ""),
        prescription_required=str(d.get("prescription_required", "")),
        how_to_use=d.get("how_to_use") or None,
        how_the_drug_works=d.get("how_the_drug_works") or None,
        expert_advice=d.get("expert_advice") or None,
        image_url=d.get("image_url") or None,
        image_status=d.get("image_status") or None,
        salt_count=int(d["salt_count"]) if d.get("salt_count") not in (None, "") else None,
        is_combination=bool(d.get("is_combination")),
        salt_1_name=d.get("salt_1_name") or None,
        salt_1_dose=str(d.get("salt_1_dose")) if d.get("salt_1_dose") else None,
        salt_1_unit=d.get("salt_1_unit") or None,
        salt_2_name=d.get("salt_2_name") or None,
        salt_2_dose=str(d.get("salt_2_dose")) if d.get("salt_2_dose") else None,
        salt_2_unit=d.get("salt_2_unit") or None,
        salt_3_name=d.get("salt_3_name") or None,
        salt_3_dose=str(d.get("salt_3_dose")) if d.get("salt_3_dose") else None,
        salt_3_unit=d.get("salt_3_unit") or None,
        row_quality_score=int(d["row_quality_score"]) if d.get("row_quality_score") not in (None, "") else None,
    )


def paginate(rows, total, page, limit):
    return PaginatedResponse(
        total=total,
        page=page,
        limit=limit,
        pages=max(1, math.ceil(total / limit)),
        results=[row_to_slim(r) for r in rows],
    )


def fts_query(q: str) -> str:
    """
    Convert a plain-text query into an FTS5 prefix query.
    'atorva 10' → '"atorva"* "10"*'
    Strips special FTS5 chars to avoid syntax errors.
    """
    clean = re.sub(r'[^\w\s]', ' ', q).strip()
    terms = [f'"{t}"*' for t in clean.split() if t]
    return " ".join(terms) if terms else '""'


# ─────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────

@app.get("/", include_in_schema=False)
def root():
    return {
        "name":        "India Medicine API",
        "version":     "1.0.0",
        "medicines":   149413,
        "columns":     25,
        "docs":        "/docs",
        "endpoints": {
            "search":      "/search?q=atorvastatin",
            "detail":      "/medicine/{id}",
            "salt_lookup": "/salt/Atorvastatin",
            "substitute":  "/substitute/Aztor 10 Tablet",
            "category":    "/category/Cardiovascular / Statin",
            "categories":  "/category",
            "dosage_forms":"/dosage-forms",
            "stats":       "/stats",
        }
    }


@app.get("/health", tags=["Meta"])
def health():
    return {"status": "ok"}


@app.get("/stats", response_model=StatsResponse, tags=["Meta"],
         summary="Dataset statistics")
def stats(conn=Depends(db)):
    s = get_stats(conn)
    return StatsResponse(
        total_medicines=s["total"],
        valid_images=s["valid_images"] or 0,
        combinations=s["combinations"] or 0,
        avg_quality=round(s["avg_quality"] or 0, 1),
        categories=s["categories"],
        dosage_forms=s["dosage_forms"],
    )


# ── SEARCH ──────────────────────────────────

@app.get(
    "/search",
    response_model=PaginatedResponse,
    tags=["Search"],
    summary="Full-text search across product name, salt name, and composition",
)
def search(
    q:         str            = Query(...,  min_length=2, description="Search query e.g. 'atorvastatin' or 'Aztor 10'"),
    form:      Optional[str]  = Query(None, description="Filter by dosage form e.g. Tablet"),
    rx:        Optional[bool] = Query(None, description="True = prescription only, False = OTC"),
    combo:     Optional[bool] = Query(None, description="True = combination drugs only"),
    min_quality: int          = Query(0,    ge=0, le=100, description="Minimum row quality score"),
    page:      int            = Query(1,    ge=1),
    limit:     int            = Query(20,   ge=1, le=100),
    conn=Depends(db),
):
    fts = fts_query(q)
    offset = (page - 1) * limit

    # Build filter clauses
    filters = ["m.row_quality_score >= :min_quality"]
    params: dict = {"fts": fts, "min_quality": min_quality}

    if form:
        filters.append("LOWER(m.dosage_form) = LOWER(:form)")
        params["form"] = form
    if rx is not None:
        params["rx"] = str(rx)
        filters.append("m.prescription_required = :rx")
    if combo is not None:
        params["combo"] = 1 if combo else 0
        filters.append("m.is_combination = :combo")

    where = "WHERE " + " AND ".join(filters) if filters else ""

    base_sql = f"""
        FROM medicines m
        JOIN medicines_fts f ON f.id = m.id
        WHERE f.medicines_fts MATCH :fts
          AND m.row_quality_score >= :min_quality
          {"AND " + " AND ".join(filters[1:]) if len(filters) > 1 else ""}
        ORDER BY bm25(f.medicines_fts)
    """

    try:
        total = conn.execute(f"SELECT COUNT(*) {base_sql}", params).fetchone()[0]
        rows  = conn.execute(
            f"SELECT m.* {base_sql} LIMIT :limit OFFSET :offset",
            {**params, "limit": limit, "offset": offset}
        ).fetchall()
    except sqlite3.OperationalError as e:
        raise HTTPException(status_code=400, detail=f"Invalid query: {e}")

    return paginate(rows, total, page, limit)


# ── SINGLE MEDICINE ─────────────────────────

@app.get(
    "/medicine/{medicine_id}",
    response_model=Medicine,
    tags=["Lookup"],
    summary="Full details for a single medicine by ID",
)
def get_medicine(
    medicine_id: int = Path(..., description="Medicine ID from search results"),
    conn=Depends(db),
):
    row = conn.execute(
        "SELECT * FROM medicines WHERE id = ?", (medicine_id,)
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Medicine ID {medicine_id} not found.")
    return row_to_full(row)


# ── SALT LOOKUP ─────────────────────────────

@app.get(
    "/salt/{salt_name}",
    response_model=PaginatedResponse,
    tags=["Lookup"],
    summary="All branded medicines containing a given salt",
)
def salt_lookup(
    salt_name:  str          = Path(..., description="Salt name e.g. 'Atorvastatin' or 'Metformin'"),
    exact:      bool         = Query(False, description="Exact match (default: partial)"),
    form:       Optional[str]= Query(None,  description="Filter by dosage form"),
    page:       int          = Query(1, ge=1),
    limit:      int          = Query(20, ge=1, le=100),
    conn=Depends(db),
):
    offset = (page - 1) * limit
    params: dict = {"salt": salt_name, "limit": limit, "offset": offset}

    if exact:
        where = "WHERE LOWER(salt_1_name) = LOWER(:salt)"
    else:
        params["salt_like"] = f"%{salt_name}%"
        where = "WHERE LOWER(salt_composition) LIKE LOWER(:salt_like)"

    if form:
        where += " AND LOWER(dosage_form) = LOWER(:form)"
        params["form"] = form

    order = "ORDER BY product_name"

    total = conn.execute(
        f"SELECT COUNT(*) FROM medicines {where}", params
    ).fetchone()[0]

    if total == 0:
        raise HTTPException(
            status_code=404,
            detail=f"No medicines found containing salt '{salt_name}'. "
                   f"Try a partial name like 'Atorva' instead of 'Atorvastatin'."
        )

    rows = conn.execute(
        f"SELECT * FROM medicines {where} {order} LIMIT :limit OFFSET :offset",
        params
    ).fetchall()

    return paginate(rows, total, page, limit)


# ── GENERIC SUBSTITUTE FINDER ───────────────

@app.get(
    "/substitute/{product_name:path}",
    response_model=SubstituteResponse,
    tags=["Substitute"],
    summary="Find cheaper generic alternatives with the same salt composition",
)
def substitutes(
    product_name: str = Path(..., description="Branded medicine name e.g. 'Aztor 10 Tablet'"),
    same_form:    bool = Query(True,  description="Only show same dosage form (default: True)"),
    page:         int  = Query(1, ge=1),
    limit:        int  = Query(20, ge=1, le=100),
    conn=Depends(db),
):
    # Step 1 — find the original product
    row = conn.execute(
        "SELECT * FROM medicines WHERE LOWER(product_name) = LOWER(?)",
        (product_name,)
    ).fetchone()

    if not row:
        # fuzzy fallback
        row = conn.execute(
            "SELECT * FROM medicines WHERE LOWER(product_name) LIKE LOWER(?)",
            (f"%{product_name}%",)
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"Medicine '{product_name}' not found. Check spelling or use /search first."
        )

    original = dict(row)
    salt1 = original.get("salt_1_name", "")
    salt_comp = original.get("salt_composition", "")
    form = original.get("dosage_form", "")
    orig_id = original.get("id")

    if not salt1:
        raise HTTPException(
            status_code=422,
            detail=f"Salt composition could not be parsed for '{product_name}'."
        )

    # Step 2 — find all medicines with same primary salt
    offset = (page - 1) * limit
    params: dict = {
        "salt": f"%{salt1}%",
        "orig_id": orig_id,
        "limit": limit,
        "offset": offset,
    }

    form_clause = ""
    if same_form and form and form != "Other":
        form_clause = "AND LOWER(dosage_form) = LOWER(:form)"
        params["form"] = form

    where = f"""
        WHERE LOWER(salt_composition) LIKE LOWER(:salt)
          AND id != :orig_id
          {form_clause}
    """

    total = conn.execute(
        f"SELECT COUNT(*) FROM medicines {where}", params
    ).fetchone()[0]

    rows = conn.execute(
        f"SELECT * FROM medicines {where} ORDER BY product_name LIMIT :limit OFFSET :offset",
        params
    ).fetchall()

    return SubstituteResponse(
        query_product=original["product_name"],
        matched_salt=salt1,
        total_substitutes=total,
        results=[row_to_slim(r) for r in rows],
    )


# ── CATEGORY ────────────────────────────────

@app.get(
    "/category",
    response_model=CategoryListResponse,
    tags=["Category"],
    summary="List all therapeutic categories",
)
def list_categories(
    q: Optional[str] = Query(None, description="Filter category names"),
    conn=Depends(db),
):
    if q:
        rows = conn.execute(
            "SELECT DISTINCT therapeutic_category FROM medicines "
            "WHERE LOWER(therapeutic_category) LIKE LOWER(?) "
            "AND therapeutic_category != '' "
            "ORDER BY therapeutic_category",
            (f"%{q}%",)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT DISTINCT therapeutic_category FROM medicines "
            "WHERE therapeutic_category != '' "
            "ORDER BY therapeutic_category"
        ).fetchall()

    cats = [r[0] for r in rows if r[0]]
    return CategoryListResponse(total=len(cats), categories=cats)


@app.get(
    "/category/{category_name:path}",
    response_model=PaginatedResponse,
    tags=["Category"],
    summary="All medicines in a therapeutic category",
)
def medicines_by_category(
    category_name: str          = Path(..., description="e.g. 'Cardiovascular / Statin'"),
    form:          Optional[str]= Query(None, description="Filter by dosage form"),
    combo:         Optional[bool]= Query(None, description="Filter combination drugs"),
    page:          int          = Query(1, ge=1),
    limit:         int          = Query(20, ge=1, le=100),
    conn=Depends(db),
):
    offset = (page - 1) * limit
    params: dict = {"cat": category_name, "limit": limit, "offset": offset}
    filters = ["LOWER(therapeutic_category) = LOWER(:cat)"]

    if form:
        filters.append("LOWER(dosage_form) = LOWER(:form)")
        params["form"] = form
    if combo is not None:
        filters.append("is_combination = :combo")
        params["combo"] = 1 if combo else 0

    where = "WHERE " + " AND ".join(filters)

    total = conn.execute(
        f"SELECT COUNT(*) FROM medicines {where}", params
    ).fetchone()[0]

    if total == 0:
        raise HTTPException(
            status_code=404,
            detail=f"Category '{category_name}' not found. Use /category to list all categories."
        )

    rows = conn.execute(
        f"SELECT * FROM medicines {where} ORDER BY product_name LIMIT :limit OFFSET :offset",
        params
    ).fetchall()

    return paginate(rows, total, page, limit)


# ── DOSAGE FORMS ─────────────────────────────

@app.get(
    "/dosage-forms",
    tags=["Meta"],
    summary="List all dosage forms with counts",
)
def dosage_forms(conn=Depends(db)):
    rows = conn.execute(
        "SELECT dosage_form, COUNT(*) as count FROM medicines "
        "WHERE dosage_form != '' "
        "GROUP BY dosage_form ORDER BY count DESC"
    ).fetchall()
    return {
        "total_forms": len(rows),
        "forms": [{"form": r[0], "count": r[1]} for r in rows]
    }


# ─────────────────────────────────────────────
# Error handlers
# ─────────────────────────────────────────────

@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=404, content={"error": "Not found", "detail": exc.detail})


@app.exception_handler(422)
async def validation_handler(request: Request, exc):
    return JSONResponse(status_code=422, content={"error": "Validation error", "detail": str(exc)})


@app.exception_handler(500)
async def server_error_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"error": "Server error", "detail": str(exc)})
