"""Lớp kết nối LLM.

- `OpenAICompatibleLLM`: gọi API dạng /chat/completions (DeepSeek mặc định; dùng được cho
  các nhà cung cấp tương thích khác bằng cách đổi LLM_BASE_URL và LLM_MODEL).
- `NullLLM`: dùng khi chưa có API key. Mọi lời gọi đều báo lỗi để agent chuyển sang
  phương án dự phòng (phân tích bằng luật, báo cáo bằng mẫu câu).

API key chỉ đọc từ biến môi trường / file .env, không bao giờ ghi ra log.
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit, urlunsplit

import httpx

from ..config import Settings


class LLMError(Exception):
    pass


class LLMResponseError(LLMError):
    def __init__(self, message: str, usage: dict | None):
        super().__init__(message)
        self.usage = usage


class BaseLLM:
    name = "base"
    available = False

    def chat_json(self, system: str, user: str, max_tokens: int = 600) -> dict:
        raise NotImplementedError

    def chat_json_with_usage(self, system: str, user: str, max_tokens: int = 600) -> tuple[dict, dict | None]:
        return self.chat_json(system, user, max_tokens), None

    def chat_text(self, system: str, user: str, max_tokens: int = 800) -> str:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"provider": self.name, "available": self.available}


class NullLLM(BaseLLM):
    name = "none"
    available = False

    def __init__(self, reason: str = "Chưa cấu hình LLM"):
        self.reason = reason

    def chat_json(self, system: str, user: str, max_tokens: int = 600) -> dict:
        raise LLMError(self.reason)

    def chat_text(self, system: str, user: str, max_tokens: int = 800) -> str:
        raise LLMError(self.reason)

    def describe(self) -> dict:
        return {"provider": self.name, "available": False, "reason": self.reason}


class OpenAICompatibleLLM(BaseLLM):
    available = True

    def __init__(self, name: str, api_key: str, base_url: str, model: str, timeout_s: float = 20.0):
        self.name = name
        self._api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s

    def _post(self, payload: dict) -> dict:
        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=self.timeout_s,
            )
        except httpx.HTTPError as exc:  # mạng lỗi, timeout
            raise LLMError(f"Không gọi được LLM: {type(exc).__name__}") from exc
        if resp.status_code != 200:
            raise LLMError(f"LLM trả về mã lỗi {resp.status_code}")
        try:
            return resp.json()
        except ValueError as exc:
            raise LLMError("Phản hồi LLM không phải JSON") from exc

    @staticmethod
    def _content(data: dict) -> str:
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Phản hồi LLM thiếu nội dung") from exc

    def chat_json(self, system: str, user: str, max_tokens: int = 600) -> dict:
        result, _ = self.chat_json_with_usage(system, user, max_tokens)
        return result

    def chat_json_with_usage(self, system: str, user: str, max_tokens: int = 600) -> tuple[dict, dict | None]:
        controls = ({"thinking": {"type": "disabled"}}
                    if self.name == "deepseek" and self.model in {"deepseek-flash", "deepseek-v4-pro"} else {})
        data = self._post(
            {
                "model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_object"},
                "max_tokens": max_tokens,
                "temperature": 0.0,
                **controls,
            }
        )
        usage = data.get("usage")
        public_usage = {
            key: usage[key] for key in ("prompt_tokens", "completion_tokens", "total_tokens",
                                       "prompt_cache_hit_tokens", "prompt_cache_miss_tokens")
            if isinstance(usage, dict) and type(usage.get(key)) is int and usage[key] >= 0
        }
        try:
            text = self._content(data).strip()
            out = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text))
        except (LLMError, AttributeError, json.JSONDecodeError) as exc:
            raise LLMResponseError("LLM không trả về JSON hợp lệ", public_usage or None) from exc
        if not isinstance(out, dict):
            raise LLMResponseError("JSON của LLM không phải object", public_usage or None)
        return out, public_usage or None

    def chat_text(self, system: str, user: str, max_tokens: int = 800) -> str:
        data = self._post(
            {
                "model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "max_tokens": max_tokens,
                "temperature": 0.3,
            }
        )
        text = self._content(data).strip()
        if not text:
            raise LLMError("LLM trả về văn bản rỗng")
        return text

    def describe(self) -> dict:
        parsed = urlsplit(self.base_url)
        host = parsed.hostname or ""
        if ":" in host:
            host = f"[{host}]"
        netloc = host + (f":{parsed.port}" if parsed.port else "")
        public_url = urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))
        return {"provider": self.name, "available": True, "model": self.model, "base_url": public_url}


def build_llm(settings: Settings) -> BaseLLM:
    provider = settings.llm_provider
    if provider in ("none", "off", ""):
        return NullLLM("LLM đã tắt (LLM_PROVIDER=none)")
    if not settings.llm_api_key:
        return NullLLM("Chưa có API key. Đặt DEEPSEEK_API_KEY trong file .env để bật LLM.")
    if provider in ("deepseek", "openai_compatible"):
        return OpenAICompatibleLLM(
            name=provider,
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            timeout_s=settings.llm_timeout_s,
        )
    return NullLLM(f"LLM_PROVIDER '{provider}' chưa được hỗ trợ")
