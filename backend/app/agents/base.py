"""Hạ tầng chung cho các agent: thông điệp có cấu trúc và lớp Agent cơ sở."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from ..db import now_iso


@dataclass
class Message:
    sender: str
    receiver: str
    type: str
    payload: dict[str, Any]
    task_id: str = ""
    timeout_ms: int | None = None
    message_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = field(default_factory=now_iso)


class AgentError(Exception):
    """Lỗi nghiệp vụ có mã, ví dụ PROFILE_MISSING, NO_CANDIDATES."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code
        self.message = message


class Agent:
    """Mỗi agent khai báo `handlers`: loại thông điệp → hàm xử lý payload, trả về dict."""

    name = "agent"

    def __init__(self) -> None:
        self.handlers: dict[str, Callable[[dict], dict]] = {}

    def handle(self, msg: Message) -> Message:
        handler = self.handlers.get(msg.type)
        if handler is None:
            raise AgentError("UNSUPPORTED_MESSAGE", f"{self.name} không xử lý loại {msg.type}")
        result = handler(msg.payload)
        if not isinstance(result, dict):
            raise AgentError("INVALID_RESPONSE", f"{self.name} trả về kiểu {type(result).__name__}")
        return Message(
            sender=self.name, receiver=msg.sender, type=f"{msg.type}_RESULT", payload=result, task_id=msg.task_id
        )
