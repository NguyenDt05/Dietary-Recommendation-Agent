import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402
from app.db import Database  # noqa: E402
from app.llm.client import BaseLLM, LLMError, NullLLM  # noqa: E402
from app.schemas import PreferencesIn, ProfileIn  # noqa: E402
from app.services import build_services  # noqa: E402

NOW = datetime(2026, 10, 29, 11, 45).astimezone()


class FakeLLM(BaseLLM):
    """LLM giả để kiểm thử: trả JSON / văn bản cho trước, hoặc báo lỗi."""

    name = "fake"
    available = True

    def __init__(self, json_reply=None, text_reply=None, fail=False):
        self.json_reply, self.text_reply, self.fail = json_reply, text_reply, fail
        self.calls = 0

    def chat_json(self, system, user, max_tokens=600):
        self.calls += 1
        if self.fail or self.json_reply is None:
            raise LLMError("fake failure")
        return self.json_reply

    def chat_text(self, system, user, max_tokens=800):
        self.calls += 1
        if self.fail or self.text_reply is None:
            raise LLMError("fake failure")
        return self.text_reply(user) if callable(self.text_reply) else self.text_reply


def make_services(llm=None, **settings_overrides):
    settings = Settings()
    settings.random_seed = 123
    settings.kg_backend = "networkx"  # unit tests must not require a running Neo4j server
    settings.chatbot_offline = False  # offline tests opt in through settings_overrides
    for k, v in settings_overrides.items():
        setattr(settings, k, v)
    return build_services(settings, db=Database(":memory:"), llm=llm or NullLLM("test"))


def add_user(svc, allergens=None, **profile_kw):
    uid = svc.db.create_user("Test")
    profile = dict(age=55, weight_kg=62, height_cm=160, diabetes_type="type2", cmax_kcal=1800)
    profile.update(profile_kw)
    svc.db.save_profile(uid, ProfileIn(**profile).model_dump())
    svc.db.save_preferences(
        uid,
        PreferencesIn(
            allergens=allergens or [], preferred_cooking=["hap", "luoc"], cuisine_tags=["truyen_thong"]
        ).model_dump(),
    )
    return uid


@pytest.fixture
def svc():
    s = make_services()
    yield s
    s.coordinator.shutdown()
