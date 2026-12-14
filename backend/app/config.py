"""Cấu hình ứng dụng: đọc từ biến môi trường và file .env ở thư mục gốc dự án."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
FRONTEND_DIR = PROJECT_DIR / "frontend"


def load_dotenv(path: Path) -> None:
    """Đọc file .env đơn giản (KEY=VALUE). Biến đã có trong môi trường được giữ nguyên."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv(PROJECT_DIR / ".env")


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class SafetyThresholds:
    """Ngưỡng của bộ luật an toàn (mg/dL). Cần xác nhận với bác sĩ trước khi dùng thật."""

    hypo_level1: float = 70.0  # S1: hạ đường huyết
    hypo_level2: float = 54.0  # S1: hạ đường huyết mức 2, cần trợ giúp ngay
    hyper_alert: float = 240.0  # S2: tăng đường huyết, kiểm tra ceton (típ 1)
    glucose_min_valid: float = 20.0  # S10
    glucose_max_valid: float = 600.0  # S10
    exercise_min_gpre_risky_meds: float = 100.0  # S9


@dataclass(frozen=True)
class RewardWeights:
    """Trọng số hàm phần thưởng (DESIGN.md mục 5.2)."""

    w_glucose: float = 0.7
    w_satisfaction: float = 0.3
    over_target_scale: float = 60.0
    cmax_penalty: float = 0.2


# Tỷ lệ calo theo bữa so với Cmax
MEAL_SHARES = {"breakfast": 0.25, "lunch": 0.35, "dinner": 0.30, "snack": 0.10}
MEAL_LABELS = {"breakfast": "bữa sáng", "lunch": "bữa trưa", "dinner": "bữa tối", "snack": "bữa phụ"}

# Mục tiêu đường huyết mặc định (theo ADA cho người trưởng thành, không mang thai).
# Người dùng / bác sĩ có thể sửa trong hồ sơ.
DEFAULT_TARGET_LOW = 80
DEFAULT_TARGET_HIGH = 180

DISCLAIMER = (
    "Thông tin mang tính hỗ trợ dinh dưỡng, không thay thế chẩn đoán hay chỉ định của bác sĩ. "
    "Không tự ý thay đổi thuốc hoặc liều insulin dựa trên ứng dụng này."
)


@dataclass
class Settings:
    prediction_model: str = field(default_factory=lambda: os.getenv("PREDICTION_MODEL", "bayesian").strip().lower())
    db_path: str = field(default_factory=lambda: os.getenv("DB_PATH", str(PROJECT_DIR / "dietary_agent.db")))
    kg_backend: str = field(default_factory=lambda: os.getenv("KG_BACKEND", "networkx").strip().lower())
    neo4j_uri: str = field(default_factory=lambda: os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"))
    neo4j_user: str = field(default_factory=lambda: os.getenv("NEO4J_USER", "neo4j"))
    neo4j_password: str = field(default_factory=lambda: os.getenv("NEO4J_PASSWORD", ""))
    neo4j_database: str = field(default_factory=lambda: os.getenv("NEO4J_DATABASE", "neo4j"))
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "deepseek").strip().lower())
    chatbot_offline: bool = field(default_factory=lambda: _env_bool(
        "CHATBOT_OFFLINE", os.getenv("LLM_PROVIDER", "deepseek").strip().lower() == "none"))
    chatbot_model_dir: Path = field(default_factory=lambda: Path(
        os.getenv("CHATBOT_MODEL_DIR", str(PROJECT_DIR / "models" / "chatbot"))))
    llm_api_key: str = field(
        default_factory=lambda: os.getenv("LLM_API_KEY") or os.getenv("DEEPSEEK_API_KEY") or ""
    )
    llm_base_url: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", "https://api.deepseek.com"))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "deepseek-chat"))
    llm_timeout_s: float = field(default_factory=lambda: float(os.getenv("LLM_TIMEOUT_S", "20")))
    llm_polish_report: bool = field(default_factory=lambda: _env_bool("LLM_POLISH_REPORT", True))
    rag_generation_enabled: bool = field(default_factory=lambda: _env_bool("RAG_GENERATION_ENABLED", False))
    rag_deepseek_enabled: bool = field(default_factory=lambda: _env_bool("RAG_DEEPSEEK_ENABLED", False))
    rag_retrieval_mode: str = field(default_factory=lambda: os.getenv("RAG_RETRIEVAL_MODE", "bm25").strip().lower())
    agent_timeout_s: float = field(default_factory=lambda: float(os.getenv("AGENT_TIMEOUT_S", "30")))
    random_seed: int | None = None
    safety: SafetyThresholds = field(default_factory=SafetyThresholds)
    reward: RewardWeights = field(default_factory=RewardWeights)
    data_dir: Path = DATA_DIR
