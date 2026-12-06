"""Pydantic request/response models for the public API contract."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PhotoRole = Literal["top_down", "angle_45", "scale", "label", "leftover", "other"]
ScaleMode = Literal["auto", "cumulative", "direct", "manual", "none"]
OilLevel = Literal["light", "standard", "rich"]
MealStatus = Literal["review", "saved", "processing", "failed"]


class Macros(BaseModel):
    energy_kcal: float = 0.0
    protein_g: float = 0.0
    carb_g: float = 0.0
    fat_g: float = 0.0
    fiber_g: float = 0.0
    sugar_g: float = 0.0
    sodium_mg: float = 0.0
    sat_fat_g: float = 0.0
    trans_fat_g: float = 0.0


class UserOut(BaseModel):
    id: str
    email: str | None = None
    timezone: str


class AuthMeResponse(BaseModel):
    user: UserOut
    csrf_token: str


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=512)


class PhotoInput(BaseModel):
    photo_id: str
    role: PhotoRole = "top_down"


class ManualWeight(BaseModel):
    temp_id_or_hint: str = Field(min_length=1, max_length=120)
    grams: float = Field(gt=0, le=5000)


class AnalyzeMetadata(BaseModel):
    note: str | None = Field(default=None, max_length=2000)
    eaten_at: str | None = None
    photos: list[PhotoInput] = Field(default_factory=list, max_length=8)
    scale_mode: ScaleMode = "auto"
    oil_level: OilLevel | None = None
    manual_weights: list[ManualWeight] = Field(default_factory=list, max_length=16)
    kitchenware_ids: list[str] = Field(default_factory=list, max_length=16)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class AnalyzeResponse(BaseModel):
    job_id: str
    meal_id: str
    status: str


class ErrorInfo(BaseModel):
    code: str
    message: str
    retryable: bool


class JobResponse(BaseModel):
    job_id: str
    meal_id: str
    status: str
    stage: str | None = None
    progress: float = 0.0
    provider: str | None = None
    attempt: int = 0
    message: str | None = None
    error: ErrorInfo | None = None


class PhotoOut(BaseModel):
    id: str
    role: str
    url: str


class MealItemOut(BaseModel):
    id: str
    temp_id: str
    name: str
    brand: str | None = None
    grams: float
    grams_range: list[float]
    eaten_fraction: float
    unit: str | None = None
    per_100g: Macros | None = None
    kcal: float
    kcal_range: list[float]
    protein_g: float
    carb_g: float
    fat_g: float
    fiber_g: float
    sodium_mg: float
    source: str
    source_id: str | None = None
    source_label: str
    confidence: float
    flags: list[str] = Field(default_factory=list)
    oil_delta_g: float
    oil_basis: str
    is_user_corrected: bool = False
    evidence: str | None = None


class Totals(BaseModel):
    kcal: float
    protein_g: float
    carb_g: float
    fat_g: float
    fiber_g: float
    sodium_mg: float


class MealOut(BaseModel):
    id: str
    status: MealStatus
    eaten_at: str
    local_date: str
    title: str | None = None
    note: str | None = None
    oil_level: OilLevel | str = "standard"
    scale_mode: str = "auto"
    provider: str | None = None
    model: str | None = None
    fallback_used: bool = False
    confidence: float = 0.0
    cost_usd: float = 0.0
    latency_ms: int | None = None
    photos: list[PhotoOut] = Field(default_factory=list)
    items: list[MealItemOut] = Field(default_factory=list)
    totals: Totals
    totals_range: dict[str, list[float]] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    ambiguities: list[dict[str, Any]] = Field(default_factory=list)


class MealSummary(BaseModel):
    id: str
    status: MealStatus
    eaten_at: str
    local_date: str
    title: str | None = None
    confidence: float = 0.0
    provider: str | None = None
    model: str | None = None
    fallback_used: bool = False
    cost_usd: float = 0.0
    latency_ms: int | None = None
    photo_url: str | None = None
    item_count: int = 0
    totals: Totals
    totals_range: dict[str, list[float]] = Field(default_factory=dict)


class MealsResponse(BaseModel):
    meals: list[MealSummary]
    has_more: bool = False


class TodayResponse(BaseModel):
    meals: list[MealSummary]
    totals: Totals
    totals_range: dict[str, list[float]]


class PatchItem(BaseModel):
    id: str = Field(min_length=1)
    grams: float | None = Field(default=None, gt=0, le=5000)
    eaten_fraction: float | None = Field(default=None, ge=0, le=1)
    oil_level: OilLevel | None = None
    food_id: str | None = None
    name: str | None = Field(default=None, max_length=200)
    remove: bool = False


class PatchMealRequest(BaseModel):
    oil_level: OilLevel | None = None
    note: str | None = Field(default=None, max_length=2000)
    eaten_at: str | None = None
    kitchenware_overrides: dict[str, Any] | None = None
    items: list[PatchItem] = Field(default_factory=list, max_length=64)


class RepeatMealRequest(BaseModel):
    eaten_at: str | None = None


class FoodSearchItem(BaseModel):
    id: str
    name: str
    kind: str = "food"
    source: str
    source_label: str
    per_100g: Macros | None = None
    serving_grams: float | None = None
    density_g_ml: float | None = None
    baseline_oil_g_per_100g: float | None = None
    oil_basis: str = "unknown"
    confidence: float | None = None


class FoodSearchResponse(BaseModel):
    items: list[FoodSearchItem]


class PersonalFoodCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
    per_100g: Macros
    portion: dict[str, Any] | None = None


class PersonalFoodOut(BaseModel):
    id: str
    name: str
    brand: str | None = None
    source: str
    per_100g: Macros
    portion: dict[str, Any] | None = None
    use_count: int = 0


class KitchenwareItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=1, max_length=120)
    type: str = Field(min_length=1, max_length=40)
    shape: str | None = None
    diameter_cm: float | None = Field(default=None, gt=0, le=200)
    height_cm: float | None = Field(default=None, gt=0, le=100)
    volume_ml: float | None = Field(default=None, gt=0, le=10000)
    volume_basis: str = "brim_full"
    fill_fraction: float = Field(default=0.8, gt=0, le=1)
    tare_weight_g: float | None = Field(default=None, ge=0, le=10000)
    material: str | None = None
    color: str | None = None
    is_default: bool = False
    source: str = "user_measured"
    confidence: float | None = Field(default=None, ge=0, le=1)
    photo_path: str | None = None
    version: int = 1


class KitchenwareResponse(BaseModel):
    version: int = 1
    items: list[KitchenwareItem]
    defaults: dict[str, Any] = Field(default_factory=dict)


class KitchenwarePutRequest(BaseModel):
    items: list[KitchenwareItem] = Field(max_length=50)


class ProfileOut(BaseModel):
    goals: dict[str, Any] = Field(default_factory=dict)
    units: str = "metric"
    oil_default: str = "standard"
    dietary: dict[str, Any] = Field(default_factory=dict)
    privacy: dict[str, Any] = Field(default_factory=dict)
    hide_calories: bool = False
    updated_at: str | None = None


class ProfilePatch(BaseModel):
    goals: dict[str, Any] | None = None
    units: Literal["metric", "imperial"] | None = None
    oil_default: OilLevel | None = None
    dietary: dict[str, Any] | None = None
    privacy: dict[str, Any] | None = None
    hide_calories: bool | None = None


class DeleteMeRequest(BaseModel):
    password: str = Field(min_length=1, max_length=512)
    confirm: str = Field(min_length=1, max_length=20)

    @field_validator("confirm")
    @classmethod
    def _confirm_delete(cls, value: str) -> str:
        if value != "DELETE":
            raise ValueError('confirm must be exactly "DELETE"')
        return value


class HealthResponse(BaseModel):
    status: str


class DeletedResponse(BaseModel):
    deleted: bool
