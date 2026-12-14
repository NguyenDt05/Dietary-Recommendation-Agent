"""Schema dữ liệu (Pydantic) cho API, thông điệp giữa các agent và báo cáo đầu ra."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .config import DEFAULT_TARGET_HIGH, DEFAULT_TARGET_LOW

DiabetesType = Literal["type1", "type2", "prediabetes"]
MealType = Literal["breakfast", "lunch", "dinner", "snack"]
GlucoseUnit = Literal["mg/dL", "mmol/L"]
Medication = Literal["metformin", "sulfonylurea", "insulin", "sglt2", "dpp4", "glp1", "other"]


# ---------------------------------------------------------------- Hồ sơ người dùng
class UserCreate(BaseModel):
    display_name: str = Field(default="Người dùng", min_length=1, max_length=60)


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=500)


class ChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=500)
    history: list[ChatTurn] = Field(default_factory=list, max_length=8)
    user_id: int | None = Field(default=None, gt=0)
    meal_type: MealType | None = None
    g_pre: float | None = Field(default=None, ge=20, le=600)
    conversation_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    report_id: str | None = Field(default=None, min_length=1, max_length=60)
    option_index: int | None = Field(default=None, ge=0, le=2)
    plan_version: int | None = Field(default=None, ge=0)


class ProfileIn(BaseModel):
    age: int = Field(ge=1, le=120)
    sex: Literal["male", "female", "other"] = "other"
    weight_kg: float = Field(ge=20, le=300)
    height_cm: float = Field(ge=80, le=250)
    diabetes_type: DiabetesType = "type2"
    uses_insulin: bool = False
    medications: list[Medication] = Field(default_factory=list)
    cmax_kcal: int = Field(ge=800, le=5000, description="Ngưỡng calo/ngày do bác sĩ chỉ định")
    target_low: int = Field(default=DEFAULT_TARGET_LOW, ge=60, le=140)
    target_high: int = Field(default=DEFAULT_TARGET_HIGH, ge=110, le=250)

    @model_validator(mode="after")
    def _check_targets(self) -> "ProfileIn":
        if self.target_low >= self.target_high:
            raise ValueError("target_low phải nhỏ hơn target_high")
        return self

    @property
    def risky_hypo_meds(self) -> bool:
        """Dùng insulin hoặc sulfonylurea: nguy cơ hạ đường huyết cao hơn."""
        return self.uses_insulin or "insulin" in self.medications or "sulfonylurea" in self.medications


class PreferencesIn(BaseModel):
    allergens: list[str] = Field(default_factory=list, description="Mã dị ứng, ví dụ 'hai_san'")
    excluded_foods: list[str] = Field(default_factory=list, description="food_id không ăn được")
    liked_foods: list[str] = Field(default_factory=list)
    preferred_cooking: list[str] = Field(default_factory=list, description="Mã cách chế biến, ví dụ 'hap'")
    cuisine_tags: list[str] = Field(default_factory=list, description="Ví dụ 'truyen_thong'")
    ratings: dict[str, int] = Field(default_factory=dict, description="food_id -> -1 / 0 / 1")

    @field_validator("ratings")
    @classmethod
    def _check_ratings(cls, v: dict[str, int]) -> dict[str, int]:
        return {k: max(-1, min(1, int(r))) for k, r in v.items()}


# ---------------------------------------------------------------- Yêu cầu trước / sau bữa ăn
class RecommendationRequest(BaseModel):
    meal_type: MealType
    g_pre: float | None = Field(default=None, gt=0)
    g_pre_unit: GlucoseUnit = "mg/dL"
    use_cgm: bool = False
    question: str | None = Field(default=None, max_length=500)
    insulin_units: float | None = Field(default=None, ge=0, le=100)
    confirm_unusual: bool = False


class PlanItemIn(BaseModel):
    food_id: str
    grams: float = Field(gt=0, le=1500)


class MealLogIn(BaseModel):
    adherence: Literal["FOLLOWED", "ALTERNATIVE", "OTHER"]
    option_index: int | None = Field(default=None, ge=0, le=2)
    items: list[PlanItemIn] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> "MealLogIn":
        if self.adherence in ("FOLLOWED", "ALTERNATIVE") and self.option_index is None:
            self.option_index = 0 if self.adherence == "FOLLOWED" else 1
        if self.adherence == "OTHER" and not self.items:
            raise ValueError("Cần nhập danh sách món khi chọn 'Tôi ăn món khác'")
        return self


class FeedbackIn(BaseModel):
    g_post: float = Field(gt=0)
    g_post_unit: GlucoseUnit = "mg/dL"
    rating_type: Literal["heart", "stars", "abandoned", "nausea"]
    stars: int | None = Field(default=None, ge=1, le=5)

    @model_validator(mode="after")
    def _check(self) -> "FeedbackIn":
        if self.rating_type == "stars" and self.stars is None:
            raise ValueError("Cần chọn số sao")
        return self


class GlucoseIn(BaseModel):
    value: float = Field(gt=0)
    unit: GlucoseUnit = "mg/dL"
    kind: Literal["pre", "post", "other"] = "other"


# ---------------------------------------------------------------- Đối tượng nội bộ
class MealIntent(BaseModel):
    intent: Literal["MEAL_RECOMMENDATION", "OTHER"] = "MEAL_RECOMMENDATION"
    meal_type: MealType | None = None
    must_include: list[list[str]] = Field(default_factory=list, description="Mỗi nhóm: chọn một trong các food_id")
    avoid: list[str] = Field(default_factory=list)
    goal: str = "limit_glucose_spike"
    medical_flags: list[str] = Field(default_factory=list)
    confidence: float = 1.0
    source: Literal["llm", "rules", "none"] = "none"
    mentions: list[str] = Field(default_factory=list, description="Từ khoá món đã nhận ra")


class GlucoseContext(BaseModel):
    g_pre: float
    source: Literal["manual", "cgm_mock"]
    unit_original: GlucoseUnit = "mg/dL"
    trend_per_15min: float | None = None
    unusual: bool = False


class PlanItem(BaseModel):
    food_id: str
    name: str
    grams: float
    role: Literal["carb", "protein", "veg", "fruit", "snack"]
    kcal: float
    carb_g: float
    fiber_g: float
    protein_g: float
    fat_g: float
    gl: float


class Totals(BaseModel):
    kcal: float
    carb_g: float
    avail_carb_g: float
    fiber_g: float
    protein_g: float
    fat_g: float
    gl: float


class Candidate(BaseModel):
    candidate_id: str
    items: list[PlanItem]
    totals: Totals
    prior_taste: float = 0.0


class Prediction(BaseModel):
    g_pre: float
    g_post_mean: float
    g_post_sd: float | None = None
    interval_80: tuple[float, float] | None = None
    target: tuple[int, int]
    status: Literal["IN_RANGE", "NEAR_LIMIT", "ABOVE_RANGE", "BELOW_RANGE"]
    model_version: str
    confidence: Literal["cao", "trung bình", "thấp"]
    n_personal_obs: int = 0


class SafetyNotice(BaseModel):
    code: str
    level: Literal["info", "warning", "danger"]
    title: str
    message: str


class Evidence(BaseModel):
    chunk_id: str
    doc_id: str
    title: str
    section: str
    source: str
    quote_short: str
    score: float


class KGPath(BaseModel):
    nodes: list[str]
    sources: list[str] = Field(default_factory=list)
    polarity: Literal["good", "caution"] = "good"


class Explanation(BaseModel):
    kg_paths: list[KGPath] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class AdviceItem(BaseModel):
    kind: Literal["food_order", "activity", "calorie", "portion", "general"]
    text: str
    evidence_chunk_id: str | None = None


class MealOption(BaseModel):
    label: str
    candidate: Candidate
    prediction: Prediction
    satisfaction_estimate: float
    score: float
    explanation: Explanation = Field(default_factory=Explanation)
    safety_note: str | None = None


class CalorieStatus(BaseModel):
    cmax: int
    consumed_today: float
    this_meal: float
    remaining_after: float
    meal_budget: float


class Report(BaseModel):
    report_id: str
    user_id: int
    meal_type: MealType
    created_at: str
    status: Literal["OK", "WARNING", "BLOCKED", "NO_CANDIDATES", "NEED_CONFIRMATION"]
    safety_notices: list[SafetyNotice] = Field(default_factory=list)
    intent: MealIntent | None = None
    glucose: GlucoseContext | None = None
    options: list[MealOption] = Field(default_factory=list)
    calories: CalorieStatus | None = None
    advice: list[AdviceItem] = Field(default_factory=list)
    narrative: str = ""
    narrative_source: Literal["template", "llm"] = "template"
    notes: list[str] = Field(default_factory=list)
    disclaimer: str = ""
