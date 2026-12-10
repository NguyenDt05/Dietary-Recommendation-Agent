"""Request and call correlation for the optional experiment collector."""
from contextvars import ContextVar

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
call_id: ContextVar[str | None] = ContextVar("call_id", default=None)
parent_call_id: ContextVar[str | None] = ContextVar("parent_call_id", default=None)
