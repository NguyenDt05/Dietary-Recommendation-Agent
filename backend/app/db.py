"""Lớp truy cập dữ liệu SQLite (thư viện chuẩn sqlite3)."""

from __future__ import annotations

import json
import hashlib
import secrets
import sqlite3
import threading
from datetime import datetime
from typing import Any, Callable

from .telemetry import call_id, parent_call_id, request_id

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    display_name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_tokens (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS glucose_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    value_mgdl REAL NOT NULL,
    source TEXT NOT NULL,
    kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recommendations (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    meal_type TEXT NOT NULL,
    status TEXT NOT NULL,
    context TEXT NOT NULL,
    report TEXT NOT NULL,
    options TEXT NOT NULL,
    model_versions TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_conversations (
    id TEXT PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    expires_unix INTEGER NOT NULL,
    state TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_expiration ON chat_conversations(expires_unix);
CREATE TABLE IF NOT EXISTS meal_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rec_id TEXT NOT NULL REFERENCES recommendations(id) ON DELETE CASCADE,
    eaten_at TEXT NOT NULL,
    meal_type TEXT NOT NULL,
    adherence TEXT NOT NULL,
    option_index INTEGER,
    items TEXT NOT NULL,
    totals TEXT NOT NULL,
    g_pre REAL NOT NULL,
    predicted_mean REAL,
    insulin_units REAL
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meal_log_id INTEGER NOT NULL UNIQUE REFERENCES meal_logs(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    g_post REAL NOT NULL,
    rating_type TEXT NOT NULL,
    stars INTEGER,
    satisfaction REAL,
    reward REAL,
    used_for_bandit INTEGER NOT NULL,
    used_for_predictor INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS model_state (
    scope_key TEXT NOT NULL,
    model_name TEXT NOT NULL,
    state TEXT NOT NULL,
    version INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (scope_key, model_name)
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    task_id TEXT,
    sender TEXT,
    receiver TEXT,
    type TEXT,
    ok INTEGER,
    latency_ms REAL,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_meal_logs_user ON meal_logs(user_id, eaten_at);
CREATE INDEX IF NOT EXISTS idx_glucose_user ON glucose_readings(user_id, ts);
"""


def now_iso(now: datetime | None = None) -> str:
    return (now or datetime.now().astimezone()).isoformat(timespec="seconds")


class Database:
    """Kết nối SQLite dùng chung, có khoá để an toàn khi nhiều luồng truy cập."""

    def __init__(self, path: str = ":memory:", audit: bool = True,
                 observer: Callable[[dict], None] | None = None):
        self.path = path
        self.audit_enabled = audit
        self.observer = observer
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # ------------------------------------------------------------ tiện ích
    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def _all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------ người dùng
    def create_user(self, display_name: str, now: datetime | None = None) -> int:
        cur = self._exec("INSERT INTO users(display_name, created_at) VALUES (?, ?)", (display_name, now_iso(now)))
        return int(cur.lastrowid)

    def issue_user_token(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        self._exec("INSERT INTO user_tokens(user_id, token_hash) VALUES (?, ?) "
                   "ON CONFLICT(user_id) DO UPDATE SET token_hash = excluded.token_hash", (user_id, digest))
        return token

    def user_for_token(self, token: str) -> int | None:
        if not token:
            return None
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        row = self._one("SELECT user_id FROM user_tokens WHERE token_hash = ?", (digest,))
        return int(row["user_id"]) if row else None

    def get_user(self, user_id: int) -> dict | None:
        row = self._one("SELECT * FROM users WHERE id = ?", (user_id,))
        return dict(row) if row else None

    def list_users(self) -> list[dict]:
        return [dict(r) for r in self._all("SELECT * FROM users ORDER BY id")]

    def delete_user(self, user_id: int) -> None:
        self._exec("DELETE FROM users WHERE id = ?", (user_id,))
        self._exec("DELETE FROM model_state WHERE scope_key = ?", (f"user:{user_id}",))

    def save_profile(self, user_id: int, data: dict, now: datetime | None = None) -> None:
        self._exec(
            "INSERT INTO profiles(user_id, data, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (user_id, json.dumps(data, ensure_ascii=False), now_iso(now)),
        )

    def get_profile(self, user_id: int) -> dict | None:
        row = self._one("SELECT data FROM profiles WHERE user_id = ?", (user_id,))
        return json.loads(row["data"]) if row else None

    def save_preferences(self, user_id: int, data: dict, now: datetime | None = None) -> None:
        self._exec(
            "INSERT INTO preferences(user_id, data, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (user_id, json.dumps(data, ensure_ascii=False), now_iso(now)),
        )

    def get_preferences(self, user_id: int) -> dict | None:
        row = self._one("SELECT data FROM preferences WHERE user_id = ?", (user_id,))
        return json.loads(row["data"]) if row else None

    # ------------------------------------------------------------ đường huyết
    def add_glucose(self, user_id: int, value: float, source: str, kind: str, now: datetime | None = None) -> int:
        cur = self._exec(
            "INSERT INTO glucose_readings(user_id, ts, value_mgdl, source, kind) VALUES (?, ?, ?, ?, ?)",
            (user_id, now_iso(now), float(value), source, kind),
        )
        return int(cur.lastrowid)

    def recent_glucose(self, user_id: int, limit: int = 10) -> list[dict]:
        rows = self._all(
            "SELECT * FROM glucose_readings WHERE user_id = ? ORDER BY ts DESC, id DESC LIMIT ?", (user_id, limit)
        )
        return [dict(r) for r in rows]

    # ------------------------------------------------------------ gợi ý
    def save_recommendation(
        self,
        rec_id: str,
        user_id: int,
        meal_type: str,
        status: str,
        context: dict,
        report: dict,
        options: list[dict],
        model_versions: dict,
        now: datetime | None = None,
    ) -> None:
        self._exec(
            "INSERT INTO recommendations(id, user_id, ts, meal_type, status, context, report, options, model_versions) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                rec_id,
                user_id,
                now_iso(now),
                meal_type,
                status,
                json.dumps(context, ensure_ascii=False),
                json.dumps(report, ensure_ascii=False),
                json.dumps(options, ensure_ascii=False),
                json.dumps(model_versions, ensure_ascii=False),
            ),
        )

    def get_recommendation(self, rec_id: str) -> dict | None:
        row = self._one("SELECT * FROM recommendations WHERE id = ?", (rec_id,))
        if not row:
            return None
        d = dict(row)
        for k in ("context", "report", "options", "model_versions"):
            d[k] = json.loads(d[k])
        return d

    def create_chat(self, user_id: int | None, now: int, ttl: int) -> tuple[str, int, dict]:
        conversation_id = secrets.token_hex(16)
        self._exec("DELETE FROM chat_conversations WHERE expires_unix <= ?", (now,))
        self._exec("INSERT INTO chat_conversations VALUES (?, ?, 0, ?, '{}')",
                   (conversation_id, user_id, now + ttl))
        return conversation_id, 0, {}

    def read_chat(self, conversation_id: str, user_id: int | None, now: int) -> tuple[str, int, dict] | None:
        row = self._one("SELECT revision, state FROM chat_conversations "
                        "WHERE id = ? AND user_id IS ? AND expires_unix > ?",
                        (conversation_id, user_id, now))
        return (conversation_id, row["revision"], json.loads(row["state"])) if row else None

    def save_chat(self, conversation_id: str, user_id: int | None, revision: int, state: dict,
                  now: int, ttl: int) -> bool:
        return self._exec(
            "UPDATE chat_conversations SET revision = revision + 1, expires_unix = ?, state = ? "
            "WHERE id = ? AND user_id IS ? AND revision = ? AND expires_unix > ?",
            (now + ttl, json.dumps(state, ensure_ascii=False), conversation_id, user_id, revision, now),
        ).rowcount == 1

    # ------------------------------------------------------------ bữa ăn và phản hồi
    def add_meal_log(
        self,
        user_id: int,
        rec_id: str,
        meal_type: str,
        adherence: str,
        option_index: int | None,
        items: list[dict],
        totals: dict,
        g_pre: float,
        predicted_mean: float | None,
        insulin_units: float | None,
        now: datetime | None = None,
        chat_version: tuple[str, int] | None = None,
    ) -> int:
        params = (
            user_id, rec_id, now_iso(now), meal_type, adherence, option_index,
            json.dumps(items, ensure_ascii=False), json.dumps(totals, ensure_ascii=False),
            g_pre, predicted_mean, insulin_units,
        )
        state_check = ""
        if chat_version is not None:
            state_check = (" AND EXISTS (SELECT 1 FROM chat_conversations "
                           "WHERE id = ? AND revision = ? AND user_id = ? AND expires_unix > unixepoch())")
            params += (*chat_version, user_id)
        cur = self._exec(
            "INSERT INTO meal_logs(user_id, rec_id, eaten_at, meal_type, adherence, option_index, items, totals, "
            "g_pre, predicted_mean, insulin_units) SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ? "
            "WHERE NOT EXISTS (SELECT 1 FROM meal_logs WHERE rec_id = ?)" + state_check,
            (*params[:11], rec_id, *params[11:]),
        )
        return int(cur.lastrowid) if cur.rowcount else 0

    def meal_log_exists_for_rec(self, rec_id: str) -> bool:
        return self._one("SELECT 1 FROM meal_logs WHERE rec_id = ?", (rec_id,)) is not None

    def get_meal_log(self, meal_log_id: int) -> dict | None:
        row = self._one("SELECT * FROM meal_logs WHERE id = ?", (meal_log_id,))
        if not row:
            return None
        d = dict(row)
        d["items"] = json.loads(d["items"])
        d["totals"] = json.loads(d["totals"])
        return d

    def meals_on_date(self, user_id: int, date_prefix: str) -> list[dict]:
        rows = self._all(
            "SELECT * FROM meal_logs WHERE user_id = ? AND substr(eaten_at, 1, 10) = ? ORDER BY eaten_at",
            (user_id, date_prefix),
        )
        out = []
        for r in rows:
            d = dict(r)
            d["items"] = json.loads(d["items"])
            d["totals"] = json.loads(d["totals"])
            out.append(d)
        return out

    def recent_meal_logs(self, user_id: int, limit: int = 3) -> list[dict]:
        rows = self._all(
            "SELECT * FROM meal_logs WHERE user_id = ? ORDER BY eaten_at DESC, id DESC LIMIT ?", (user_id, limit)
        )
        out = []
        for r in rows:
            d = dict(r)
            d["items"] = json.loads(d["items"])
            out.append(d)
        return out

    def add_feedback(
        self,
        meal_log_id: int,
        user_id: int,
        g_post: float,
        rating_type: str,
        stars: int | None,
        satisfaction: float | None,
        reward: float | None,
        used_for_bandit: bool,
        used_for_predictor: bool,
        now: datetime | None = None,
    ) -> int:
        cur = self._exec(
            "INSERT INTO feedback(meal_log_id, user_id, ts, g_post, rating_type, stars, satisfaction, reward, "
            "used_for_bandit, used_for_predictor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                meal_log_id,
                user_id,
                now_iso(now),
                g_post,
                rating_type,
                stars,
                satisfaction,
                reward,
                int(used_for_bandit),
                int(used_for_predictor),
            ),
        )
        return int(cur.lastrowid)

    def feedback_exists(self, meal_log_id: int) -> bool:
        return self._one("SELECT 1 FROM feedback WHERE meal_log_id = ?", (meal_log_id,)) is not None

    def history(self, user_id: int, limit: int = 100) -> list[dict]:
        rows = self._all(
            """
            SELECT m.id AS meal_log_id, m.rec_id, m.eaten_at, m.meal_type, m.adherence, m.items, m.totals,
                   m.g_pre, m.predicted_mean, f.g_post, f.rating_type, f.stars, f.satisfaction, f.reward
            FROM meal_logs m LEFT JOIN feedback f ON f.meal_log_id = m.id
            WHERE m.user_id = ? ORDER BY m.eaten_at DESC, m.id DESC LIMIT ?
            """,
            (user_id, limit),
        )
        out = []
        for r in rows:
            d = dict(r)
            d["items"] = json.loads(d["items"])
            d["totals"] = json.loads(d["totals"])
            out.append(d)
        return out

    def pending_feedback(self, user_id: int) -> list[dict]:
        rows = self._all(
            """
            SELECT m.id AS meal_log_id, m.eaten_at, m.meal_type, m.items FROM meal_logs m
            LEFT JOIN feedback f ON f.meal_log_id = m.id
            WHERE m.user_id = ? AND f.id IS NULL ORDER BY m.eaten_at DESC
            """,
            (user_id,),
        )
        out = []
        for r in rows:
            d = dict(r)
            d["items"] = json.loads(d["items"])
            out.append(d)
        return out

    # ------------------------------------------------------------ trạng thái mô hình
    def load_model_state(self, scope_key: str, model_name: str) -> tuple[dict, int] | None:
        row = self._one(
            "SELECT state, version FROM model_state WHERE scope_key = ? AND model_name = ?", (scope_key, model_name)
        )
        return (json.loads(row["state"]), int(row["version"])) if row else None

    def save_model_state(
        self, scope_key: str, model_name: str, state: dict, version: int, now: datetime | None = None
    ) -> None:
        self._exec(
            "INSERT INTO model_state(scope_key, model_name, state, version, updated_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(scope_key, model_name) DO UPDATE SET state = excluded.state, version = excluded.version, "
            "updated_at = excluded.updated_at",
            (scope_key, model_name, json.dumps(state), version, now_iso(now)),
        )

    # ------------------------------------------------------------ audit
    def observe(self, category: str, **fields) -> None:
        if self.observer is not None:
            self.observer({"category": category, "request_id": request_id.get(),
                           "call_id": call_id.get(), "parent_call_id": parent_call_id.get(), **fields})

    def audit(
        self,
        task_id: str,
        sender: str,
        receiver: str,
        msg_type: str,
        ok: bool,
        latency_ms: float,
        detail: Any = None,
    ) -> None:
        if not self.audit_enabled:
            return
        self._exec(
            "INSERT INTO audit_log(ts, task_id, sender, receiver, type, ok, latency_ms, detail) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                now_iso(),
                task_id,
                sender,
                receiver,
                msg_type,
                int(ok),
                round(latency_ms, 2),
                json.dumps(detail, ensure_ascii=False) if detail is not None else None,
            ),
        )
        self.observe("audit", task_id=task_id, sender=sender, receiver=receiver, type=msg_type, ok=ok,
                     latency_ms=round(latency_ms, 2), detail=detail)

    def audit_for_task(self, task_id: str) -> list[dict]:
        return [dict(r) for r in self._all("SELECT * FROM audit_log WHERE task_id = ? ORDER BY id", (task_id,))]
