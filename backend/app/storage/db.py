"""SQLite storage. Small, synchronous and guarded by a lock (calls are sub-millisecond)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from ..core.config import DATA_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL,
  pinned INTEGER NOT NULL DEFAULT 0, summary TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
  created_at REAL NOT NULL, run_id TEXT, meta TEXT NOT NULL DEFAULT '{}',
  FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_messages_conv ON messages(conversation_id, created_at);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, question TEXT NOT NULL, mode TEXT, depth TEXT,
  workflow TEXT, category TEXT, status TEXT NOT NULL, started_at REAL NOT NULL, finished_at REAL,
  plan TEXT NOT NULL DEFAULT '{}', report TEXT NOT NULL DEFAULT '{}', analytics TEXT NOT NULL DEFAULT '{}', error TEXT,
  FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS evidence (
  conversation_id TEXT NOT NULL, eid TEXT NOT NULL, run_id TEXT NOT NULL, url TEXT NOT NULL,
  canonical_url TEXT NOT NULL, platform TEXT NOT NULL, title TEXT NOT NULL, snippet TEXT NOT NULL,
  content TEXT NOT NULL, published TEXT, retrieved_at REAL NOT NULL, access TEXT NOT NULL,
  provider TEXT NOT NULL, query TEXT, score REAL, meta TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (conversation_id, eid),
  FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, day TEXT NOT NULL, run_id TEXT, model TEXT NOT NULL,
  stage TEXT, prompt_id TEXT, prompt_version INTEGER, input_tokens INTEGER NOT NULL DEFAULT 0,
  output_tokens INTEGER NOT NULL DEFAULT 0, estimated INTEGER NOT NULL DEFAULT 0, success INTEGER NOT NULL,
  error_kind TEXT, latency_ms INTEGER, grounding INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_usage_day ON usage(day);
CREATE TABLE IF NOT EXISTS search_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, day TEXT NOT NULL, run_id TEXT, provider TEXT NOT NULL,
  query TEXT, results INTEGER NOT NULL DEFAULT 0, success INTEGER NOT NULL, error TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, expires REAL NOT NULL);
"""

PACIFIC = ZoneInfo("America/Los_Angeles")   # Gemini daily quotas reset at midnight Pacific


def quota_day(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), PACIFIC).strftime("%Y-%m-%d")


def new_id() -> str:
    return uuid.uuid4().hex[:16]


class Database:
    def __init__(self, path: Path | str | None = None):
        if path is None:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            path = DATA_DIR / "discutox.db"
        self.path = str(path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            if self.path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(SCHEMA)

    # -------------------------------------------------------------- helpers
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, tuple(params))

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, tuple(params)).fetchall()]

    def one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # -------------------------------------------------------- conversations
    def create_conversation(self, title: str) -> str:
        cid = new_id()
        now = time.time()
        self.execute("INSERT INTO conversations(id,title,created_at,updated_at) VALUES(?,?,?,?)",
                     (cid, title[:120] or "New research", now, now))
        return cid

    def get_conversation(self, cid: str) -> dict[str, Any] | None:
        return self.one("SELECT * FROM conversations WHERE id=?", (cid,))

    def list_conversations(self, q: str = "", limit: int = 100) -> list[dict[str, Any]]:
        if q:
            like = f"%{q}%"
            return self.query(
                """SELECT DISTINCT c.* FROM conversations c LEFT JOIN messages m ON m.conversation_id=c.id
                   WHERE c.title LIKE ? OR m.content LIKE ? ORDER BY c.pinned DESC, c.updated_at DESC LIMIT ?""",
                (like, like, limit))
        return self.query("SELECT * FROM conversations ORDER BY pinned DESC, updated_at DESC LIMIT ?", (limit,))

    def update_conversation(self, cid: str, **fields: Any) -> None:
        allowed = {k: v for k, v in fields.items() if k in {"title", "pinned", "summary"} and v is not None}
        if not allowed:
            return
        sets = ", ".join(f"{k}=?" for k in allowed)
        self.execute(f"UPDATE conversations SET {sets}, updated_at=? WHERE id=?", (*allowed.values(), time.time(), cid))

    def touch_conversation(self, cid: str) -> None:
        self.execute("UPDATE conversations SET updated_at=? WHERE id=?", (time.time(), cid))

    def delete_conversation(self, cid: str) -> None:
        self.execute("DELETE FROM conversations WHERE id=?", (cid,))

    # ------------------------------------------------------------- messages
    def add_message(self, cid: str, role: str, content: str, run_id: str | None = None,
                    meta: dict[str, Any] | None = None) -> str:
        mid = new_id()
        self.execute("INSERT INTO messages(id,conversation_id,role,content,created_at,run_id,meta) VALUES(?,?,?,?,?,?,?)",
                     (mid, cid, role, content, time.time(), run_id, json.dumps(meta or {})))
        self.touch_conversation(cid)
        return mid

    def messages(self, cid: str) -> list[dict[str, Any]]:
        rows = self.query("SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at", (cid,))
        for r in rows:
            r["meta"] = json.loads(r["meta"] or "{}")
        return rows

    # ----------------------------------------------------------------- runs
    def create_run(self, rid: str, cid: str, question: str, mode: str, depth: str) -> None:
        self.execute("INSERT INTO runs(id,conversation_id,question,mode,depth,status,started_at) VALUES(?,?,?,?,?,?,?)",
                     (rid, cid, question, mode, depth, "running", time.time()))

    def finish_run(self, rid: str, status: str, **fields: Any) -> None:
        cols = {"status": status, "finished_at": time.time()}
        for k in ("workflow", "category", "error"):
            if fields.get(k) is not None:
                cols[k] = fields[k]
        for k in ("plan", "report", "analytics"):
            if fields.get(k) is not None:
                cols[k] = json.dumps(fields[k])
        sets = ", ".join(f"{k}=?" for k in cols)
        self.execute(f"UPDATE runs SET {sets} WHERE id=?", (*cols.values(), rid))

    def runs(self, cid: str) -> list[dict[str, Any]]:
        rows = self.query("SELECT * FROM runs WHERE conversation_id=? ORDER BY started_at", (cid,))
        for r in rows:
            for k in ("plan", "report", "analytics"):
                r[k] = json.loads(r[k] or "{}")
        return rows

    # ------------------------------------------------------------- evidence
    def save_evidence(self, cid: str, items: list[dict[str, Any]]) -> None:
        with self._lock:
            for it in items:
                self._conn.execute(
                    """INSERT OR REPLACE INTO evidence(conversation_id,eid,run_id,url,canonical_url,platform,title,snippet,
                       content,published,retrieved_at,access,provider,query,score,meta) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (cid, it["eid"], it["run_id"], it["url"], it["canonical_url"], it["platform"], it["title"],
                     it["snippet"], it["content"], it.get("published"), it["retrieved_at"], it["access"],
                     it["provider"], it.get("query"), it.get("score"), json.dumps(it.get("meta") or {})))

    def evidence(self, cid: str) -> list[dict[str, Any]]:
        rows = self.query("SELECT * FROM evidence WHERE conversation_id=? ORDER BY CAST(SUBSTR(eid,2) AS INTEGER)", (cid,))
        for r in rows:
            r["meta"] = json.loads(r["meta"] or "{}")
        return rows

    def max_evidence_number(self, cid: str) -> int:
        row = self.one("SELECT MAX(CAST(SUBSTR(eid,2) AS INTEGER)) AS n FROM evidence WHERE conversation_id=?", (cid,))
        return int(row["n"] or 0) if row else 0

    # ---------------------------------------------------------------- usage
    def record_usage(self, *, run_id: str | None, model: str, stage: str | None, prompt_id: str | None,
                     prompt_version: int | None, input_tokens: int, output_tokens: int, estimated: bool,
                     success: bool, error_kind: str | None, latency_ms: int, grounding: bool = False) -> None:
        now = time.time()
        self.execute(
            """INSERT INTO usage(ts,day,run_id,model,stage,prompt_id,prompt_version,input_tokens,output_tokens,estimated,
               success,error_kind,latency_ms,grounding) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (now, quota_day(now), run_id, model, stage, prompt_id, prompt_version, input_tokens, output_tokens,
             int(estimated), int(success), error_kind, latency_ms, int(grounding)))

    def record_search(self, *, run_id: str | None, provider: str, query: str, results: int, success: bool,
                      error: str | None = None) -> None:
        now = time.time()
        self.execute("INSERT INTO search_usage(ts,day,run_id,provider,query,results,success,error) VALUES(?,?,?,?,?,?,?,?)",
                     (now, quota_day(now), run_id, provider, query[:300], results, int(success), error))

    def requests_today(self) -> int:
        row = self.one("SELECT COUNT(*) AS n FROM usage WHERE day=?", (quota_day(),))
        return int(row["n"]) if row else 0

    def requests_today_by_model(self) -> dict[str, int]:
        return {r["model"]: r["n"] for r in self.query("SELECT model, COUNT(*) n FROM usage WHERE day=? GROUP BY model", (quota_day(),))}

    def usage_summary(self, days: int = 7) -> dict[str, Any]:
        since = (datetime.now(PACIFIC) - timedelta(days=days - 1)).strftime("%Y-%m-%d")
        today = quota_day()
        q = lambda group: self.query(  # noqa: E731
            f"""SELECT {group} AS key, COUNT(*) AS requests, SUM(success) AS ok, SUM(input_tokens) AS input_tokens,
                SUM(output_tokens) AS output_tokens, SUM(estimated) AS estimated, AVG(latency_ms) AS avg_latency_ms
                FROM usage WHERE day=? GROUP BY {group} ORDER BY requests DESC""", (today,))
        return {
            "quota_day": today,
            "today_total": self.requests_today(),
            "by_model": q("model"),
            "by_stage": q("stage"),
            "by_prompt": q("prompt_id || ' v' || COALESCE(prompt_version,'')"),
            "daily": self.query("""SELECT day, COUNT(*) requests, SUM(input_tokens) input_tokens, SUM(output_tokens) output_tokens,
                                   SUM(CASE WHEN success=0 THEN 1 ELSE 0 END) failures FROM usage WHERE day>=? GROUP BY day ORDER BY day""", (since,)),
            "search_today": self.query("""SELECT provider AS key, COUNT(*) requests, SUM(success) ok, SUM(results) results
                                          FROM search_usage WHERE day=? GROUP BY provider""", (today,)),
            "errors_today": self.query("""SELECT model, error_kind, COUNT(*) n FROM usage WHERE day=? AND success=0
                                          GROUP BY model, error_kind""", (today,)),
        }

    def prompt_stats(self) -> list[dict[str, Any]]:
        return self.query("""SELECT prompt_id, prompt_version, COUNT(*) calls, SUM(success) ok,
                             SUM(CASE WHEN error_kind='invalid_output' THEN 1 ELSE 0 END) validation_failures,
                             AVG(input_tokens) avg_input, AVG(output_tokens) avg_output, AVG(latency_ms) avg_latency_ms
                             FROM usage WHERE prompt_id IS NOT NULL GROUP BY prompt_id, prompt_version ORDER BY prompt_id""")

    # ------------------------------------------------------------- settings
    def get_setting(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(row["value"]) if row else default

    def all_settings(self) -> dict[str, Any]:
        return {r["key"]: json.loads(r["value"]) for r in self.query("SELECT key, value FROM settings")}

    def set_setting(self, key: str, value: Any) -> None:
        self.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, json.dumps(value)))

    # ---------------------------------------------------------------- cache
    def cache_get(self, key: str) -> Any:
        row = self.one("SELECT value, expires FROM cache WHERE key=?", (key,))
        if not row:
            return None
        if row["expires"] < time.time():
            self.execute("DELETE FROM cache WHERE key=?", (key,))
            return None
        return json.loads(row["value"])

    def cache_set(self, key: str, value: Any, ttl_seconds: int) -> None:
        self.execute("INSERT OR REPLACE INTO cache(key,value,expires) VALUES(?,?,?)",
                     (key, json.dumps(value), time.time() + ttl_seconds))

    # ------------------------------------------------------------ retention
    def apply_retention(self, days: int) -> int:
        if days <= 0:
            return 0
        cutoff = time.time() - days * 86400
        cur = self.execute("DELETE FROM conversations WHERE pinned=0 AND updated_at<?", (cutoff,))
        self.execute("DELETE FROM cache WHERE expires<?", (time.time(),))
        self.execute("DELETE FROM usage WHERE ts<?", (time.time() - 90 * 86400,))
        return cur.rowcount or 0

    def now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat()
