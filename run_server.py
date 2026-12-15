"""Chạy máy chủ: python run_server.py  → mở http://127.0.0.1:8000"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

if __name__ == "__main__":
    import uvicorn
    from app.config import _env_bool

    os.environ.setdefault("CHATBOT_OFFLINE", "true")
    if _env_bool("CHATBOT_OFFLINE", True):
        os.environ["LLM_PROVIDER"] = "none"
        os.environ["LLM_POLISH_REPORT"] = "false"
        os.environ["RAG_DEEPSEEK_ENABLED"] = "false"
        os.environ["RAG_GENERATION_ENABLED"] = "false"

    uvicorn.run(
        "app.main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        app_dir=str(ROOT / "backend"),
        reload=False,
    )
