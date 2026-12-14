"""API FastAPI và phục vụ giao diện web tĩnh.

Chạy:  python run_server.py   (hoặc: uvicorn app.main:app --app-dir backend --reload)
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import re
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .agents.base import AgentError
from .config import FRONTEND_DIR
from .nutrition import bmi, bmi_category, to_mgdl
from .schemas import (
    ChatRequest,
    FeedbackIn,
    GlucoseIn,
    MealLogIn,
    PreferencesIn,
    ProfileIn,
    RecommendationRequest,
    UserCreate,
)
from .services import Services, build_services
from .telemetry import request_id

_ERROR_STATUS = {
    "NOT_FOUND": 404,
    "PROFILE_MISSING": 409,
    "ALREADY_LOGGED": 409,
    "ALREADY_SUBMITTED": 409,
    "TIMEOUT": 504,
    "INTERNAL": 500,
}


def create_app(services: Services | None = None) -> FastAPI:
    holder: dict[str, Services] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        holder["s"] = services or build_services()
        yield
        holder["s"].coordinator.shutdown()
        if hasattr(holder["s"].kg, "close"):
            holder["s"].kg.close()

    app = FastAPI(title="Dietary Recommendation Agent", version=__version__, lifespan=lifespan)

    def svc() -> Services:
        return holder["s"]

    @app.middleware("http")
    async def authorize(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/") or path in {"/api/health", "/api/meta", "/api/foods", "/api/knowledge/sources", "/api/chat"} or (path == "/api/users" and request.method == "POST"):
            return await call_next(request)
        header = request.headers.get("authorization", "")
        token = header[7:] if header.startswith("Bearer ") else ""
        user_id = svc().db.user_for_token(token)
        if user_id is None:
            return JSONResponse(status_code=401, content={"detail": "Yêu cầu Bearer token hợp lệ"})
        request.state.user_id = user_id
        match = re.fullmatch(r"/api/users/(\d+)(?:/.*)?", path)
        if match and int(match.group(1)) != user_id:
            return JSONResponse(status_code=403, content={"detail": "Không có quyền truy cập người dùng này"})
        match = re.fullmatch(r"/api/recommendations/([^/]+)(?:/.*)?", path)
        if match:
            rec = svc().db.get_recommendation(match.group(1))
            if rec and rec["user_id"] != user_id:
                return JSONResponse(status_code=403, content={"detail": "Không có quyền truy cập gợi ý này"})
        match = re.fullmatch(r"/api/meal-logs/(\d+)(?:/.*)?", path)
        if match:
            meal = svc().db.get_meal_log(int(match.group(1)))
            if meal and meal["user_id"] != user_id:
                return JSONResponse(status_code=403, content={"detail": "Không có quyền truy cập bữa ăn này"})
        return await call_next(request)

    async def correlate(request: Request, call_next):
        identifier = uuid.uuid4().hex
        token = request_id.set(identifier)
        try:
            response = await call_next(request)
            response.headers["X-Dietary-Experiment-Request"] = identifier
            svc().db.observe("http_result", http_status=response.status_code, method=request.method)
            return response
        finally:
            request_id.reset(token)

    if services is not None and services.db.observer is not None:
        app.middleware("http")(correlate)

    @app.exception_handler(AgentError)
    async def agent_error_handler(_: Request, exc: AgentError):
        return JSONResponse(
            status_code=_ERROR_STATUS.get(exc.code, 400),
            content={"error": exc.code, "message": exc.message or exc.code},
        )

    def require_user(user_id: int) -> dict:
        user = svc().db.get_user(user_id)
        if not user:
            raise HTTPException(404, "Không tìm thấy người dùng")
        return user

    # ------------------------------------------------------------ hệ thống
    @app.get("/api/health")
    def health():
        s = svc()
        return {
            "status": "ok",
            "version": __version__,
            "llm": s.llm.describe(),
            "foods": len(s.catalog.foods),
            "knowledge_graph": s.kg.stats(),
            "kg_backend": "neo4j" if hasattr(s.kg, "driver") else "networkx",
            "corpus": s.retriever.stats(),
            "health_chat": s.health_chat.stats(),
        }

    @app.get("/api/knowledge/sources")
    def knowledge_sources():
        chat = svc().health_chat
        return {"reviewed_at": chat.reviewed_at, "sources": [chat._source(item) for item in chat.items]}

    @app.post("/api/chat")
    def chat(body: ChatRequest, request: Request):
        if body.user_id is not None:
            header = request.headers.get("authorization", "")
            token = header[7:] if header.startswith("Bearer ") else ""
            owner = svc().db.user_for_token(token)
            if owner is None:
                raise HTTPException(401, "Yêu cầu Bearer token hợp lệ")
            if body.user_id != owner:
                raise HTTPException(403, "Không có quyền truy cập người dùng này")
        return svc().coordinator.chat(body)

    @app.get("/api/meta")
    def meta():
        s = svc()
        c = s.catalog
        return {
            "allergens": c.meta.get("allergen_codes", {}),
            "cooking": c.meta.get("cooking_codes", {}),
            "tags": c.meta.get("tag_codes", {}),
            "data_quality": c.meta.get("data_quality"),
            "chatbot_offline": s.coordinator.agents["chatbot"].dialogue is not None,
        }

    @app.get("/api/foods")
    def foods(query: str | None = None, group: str | None = None):
        items = svc().catalog.foods
        if group:
            items = [f for f in items if f["group"] == group]
        if query:
            q = query.lower()
            items = [f for f in items if q in f["name"].lower() or any(q in a for a in f.get("aliases", []))]
        return items

    # ------------------------------------------------------------ người dùng và hồ sơ
    @app.get("/api/users")
    def list_users(request: Request):
        return [svc().db.get_user(request.state.user_id)]

    @app.post("/api/users", status_code=201)
    def create_user(body: UserCreate):
        uid = svc().db.create_user(body.display_name)
        return {**svc().db.get_user(uid), "access_token": svc().db.issue_user_token(uid)}

    @app.get("/api/users/{user_id}")
    def get_user(user_id: int):
        user = require_user(user_id)
        db = svc().db
        profile = db.get_profile(user_id)
        extra = {}
        if profile:
            b = bmi(profile["weight_kg"], profile["height_cm"])
            extra = {"bmi": b, "bmi_category": bmi_category(b)}
        return {**user, "profile": profile, "preferences": db.get_preferences(user_id), **extra}

    @app.put("/api/users/{user_id}/profile")
    def put_profile(user_id: int, body: ProfileIn):
        require_user(user_id)
        svc().db.save_profile(user_id, body.model_dump())
        b = bmi(body.weight_kg, body.height_cm)
        return {"profile": body.model_dump(), "bmi": b, "bmi_category": bmi_category(b)}

    @app.put("/api/users/{user_id}/preferences")
    def put_preferences(user_id: int, body: PreferencesIn):
        require_user(user_id)
        catalog = svc().catalog
        unknown = [f for f in body.excluded_foods + body.liked_foods + list(body.ratings) if not catalog.get(f)]
        if unknown:
            raise HTTPException(422, f"food_id không tồn tại: {sorted(set(unknown))}")
        svc().db.save_preferences(user_id, body.model_dump())
        return body.model_dump()

    @app.delete("/api/users/{user_id}", status_code=204)
    def delete_user(user_id: int):
        require_user(user_id)
        svc().db.delete_user(user_id)

    @app.get("/api/users/{user_id}/export")
    def export_user(user_id: int):
        user = require_user(user_id)
        db = svc().db
        return {
            "user": user,
            "profile": db.get_profile(user_id),
            "preferences": db.get_preferences(user_id),
            "glucose": db.recent_glucose(user_id, limit=10_000),
            "history": db.history(user_id, limit=10_000),
        }

    # ------------------------------------------------------------ đường huyết
    @app.post("/api/users/{user_id}/glucose", status_code=201)
    def add_glucose(user_id: int, body: GlucoseIn):
        require_user(user_id)
        t = svc().settings.safety
        value = to_mgdl(body.value, body.unit)
        if not (t.glucose_min_valid <= value <= t.glucose_max_valid):
            raise HTTPException(422, f"Giá trị {value:.0f} mg/dL nằm ngoài khoảng hợp lệ")
        rid = svc().db.add_glucose(user_id, value, "manual", body.kind)
        return {"id": rid, "value_mgdl": round(value, 1)}

    @app.get("/api/users/{user_id}/glucose")
    def list_glucose(user_id: int, limit: int = 50):
        require_user(user_id)
        return svc().db.recent_glucose(user_id, limit=limit)

    # ------------------------------------------------------------ gợi ý, bữa ăn, phản hồi
    @app.post("/api/users/{user_id}/recommendations")
    def recommend(user_id: int, body: RecommendationRequest):
        require_user(user_id)
        report = svc().coordinator.recommend(user_id, body)
        return report.model_dump(mode="json")

    @app.get("/api/recommendations/{rec_id}")
    def get_recommendation(rec_id: str):
        rec = svc().db.get_recommendation(rec_id)
        if not rec:
            raise HTTPException(404, "Không tìm thấy gợi ý")
        return rec["report"]

    @app.get("/api/recommendations/{rec_id}/audit")
    def audit(rec_id: str):
        return svc().db.audit_for_task(rec_id)

    @app.post("/api/recommendations/{rec_id}/meal-log", status_code=201)
    def meal_log(rec_id: str, body: MealLogIn):
        return svc().coordinator.log_meal(rec_id, body)

    @app.post("/api/meal-logs/{meal_log_id}/feedback", status_code=201)
    def feedback(meal_log_id: int, body: FeedbackIn):
        return svc().coordinator.submit_feedback(meal_log_id, body)

    @app.get("/api/users/{user_id}/pending-feedback")
    def pending(user_id: int):
        require_user(user_id)
        return svc().db.pending_feedback(user_id)

    @app.get("/api/users/{user_id}/calories/today")
    def calories_today(user_id: int):
        from datetime import datetime

        require_user(user_id)
        profile = svc().db.get_profile(user_id)
        if not profile:
            raise HTTPException(409, "Người dùng chưa hoàn tất hồ sơ")
        svc().db.observe("direct", receiver="profile", type="CALORIE_LEDGER")
        return svc().coordinator.agents["profile"].calorie_ledger(
            {"user_id": user_id, "now": datetime.now().astimezone(), "cmax": profile["cmax_kcal"]}
        )

    @app.get("/api/users/{user_id}/history")
    def history(user_id: int, limit: int = 100):
        require_user(user_id)
        return svc().db.history(user_id, limit=limit)

    if FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
    return app


app = create_app()
