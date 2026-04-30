"""
models.py — Pydantic response schemas for all API endpoints.
"""

from pydantic import BaseModel, Field
from typing import Optional


class Medicine(BaseModel):
    id:                   int
    product_name:         str
    salt_composition:     str
    dosage_form:          str
    therapeutic_category: str
    prescription_required: str
    how_to_use:           Optional[str] = None
    how_the_drug_works:   Optional[str] = None
    expert_advice:        Optional[str] = None
    image_url:            Optional[str] = None
    image_status:         Optional[str] = None
    salt_count:           Optional[int] = None
    is_combination:       Optional[bool] = None
    salt_1_name:          Optional[str] = None
    salt_1_dose:          Optional[str] = None
    salt_1_unit:          Optional[str] = None
    salt_2_name:          Optional[str] = None
    salt_2_dose:          Optional[str] = None
    salt_2_unit:          Optional[str] = None
    salt_3_name:          Optional[str] = None
    salt_3_dose:          Optional[str] = None
    salt_3_unit:          Optional[str] = None
    row_quality_score:    Optional[int] = None

    model_config = {"from_attributes": True}


class MedicineSlim(BaseModel):
    """Lighter version returned in list results — omits long text fields."""
    id:                   int
    product_name:         str
    salt_composition:     str
    dosage_form:          str
    therapeutic_category: str
    prescription_required: str
    salt_1_name:          Optional[str] = None
    salt_1_dose:          Optional[str] = None
    salt_1_unit:          Optional[str] = None
    is_combination:       Optional[bool] = None
    salt_count:           Optional[int] = None
    image_url:            Optional[str] = None
    image_status:         Optional[str] = None
    row_quality_score:    Optional[int] = None

    model_config = {"from_attributes": True}


class PaginatedResponse(BaseModel):
    total:   int   = Field(..., description="Total matching records")
    page:    int   = Field(..., description="Current page (1-indexed)")
    limit:   int   = Field(..., description="Results per page")
    pages:   int   = Field(..., description="Total pages")
    results: list[MedicineSlim]


class SubstituteResponse(BaseModel):
    query_product:    str
    matched_salt:     str
    total_substitutes: int
    results:          list[MedicineSlim]


class StatsResponse(BaseModel):
    total_medicines:  int
    valid_images:     int
    combinations:     int
    avg_quality:      float
    categories:       int
    dosage_forms:     int


class CategoryListResponse(BaseModel):
    total:      int
    categories: list[str]


class ErrorResponse(BaseModel):
    error:  str
    detail: Optional[str] = None
