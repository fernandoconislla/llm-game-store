"""Persistent, global and bounded Ollama HTTP traces for the local lab.

Captures may contain full System Prompts, user content and tool outputs.
Do not expose the deliberately open diagnostic interface on public deployments.
"""
import json
import secrets
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from threading import Lock
import sqlite3
from typing import Iterator

# The AI trace store owns its SQLite connection boundary. It does not import
# commercial database APIs or change application tables.
def _connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


@contextmanager
def _transaction(path: str) -> Iterator[sqlite3.Connection]:
    conn = _connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


MAX_TRACES = 200
MAX_TRACE_BYTES = 512_000


class TraceStore:
    """One SQLite-backed diagnostic log, never scoped by a commercial session."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._lock = Lock()

    def initialize(self):
        with _transaction(self.db_path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS ai_http_traces (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    id TEXT NOT NULL UNIQUE,
                    timestamp TEXT NOT NULL,
                    source TEXT NOT NULL,
                    user_id INTEGER,
                    generation INTEGER,
                    exchanges_json TEXT NOT NULL
                )
            """)
            db.execute("""CREATE INDEX IF NOT EXISTS idx_ai_http_traces_seq
                          ON ai_http_traces(seq DESC)""")

    def append(self, identity, exchanges, *, source="authenticated"):
        if not exchanges:
            return
        if source not in {"authenticated", "guest", "repeater", "greeting"}:
            raise ValueError("Unknown trace source")
        try:
            serialized = json.dumps(exchanges, ensure_ascii=False, allow_nan=False)
            size = len(serialized.encode("utf-8"))
        except (TypeError, ValueError):
            return
        if size > MAX_TRACE_BYTES:
            serialized = json.dumps([{
                "error": "Trace exceeds 512 KB and was not retained",
                "size_bytes": size,
            }])
        user_id = int(identity[0]) if identity is not None else None
        generation = int(identity[1]) if identity is not None and len(identity) > 1 else None
        with self._lock:
            with _transaction(self.db_path) as db:
                db.execute(
                    """INSERT INTO ai_http_traces
                       (id,timestamp,source,user_id,generation,exchanges_json)
                       VALUES(?,?,?,?,?,?)""",
                    (secrets.token_hex(8), datetime.now(timezone.utc).isoformat(),
                     source, user_id, generation, serialized),
                )
                db.execute("""
                    DELETE FROM ai_http_traces
                    WHERE seq NOT IN (
                        SELECT seq FROM ai_http_traces
                        ORDER BY seq DESC LIMIT ?
                    )
                """, (MAX_TRACES,))

    def list(self, identity=None):
        """Global newest-first history. identity is ignored for compatibility."""
        with closing(_connect(self.db_path)) as db:
            rows = db.execute(
                """SELECT id,timestamp,source,user_id,generation,exchanges_json
                   FROM ai_http_traces ORDER BY seq DESC LIMIT ?""",
                (MAX_TRACES,),
            ).fetchall()
        return [
            {
                "id": row["id"], "timestamp": row["timestamp"],
                "source": row["source"], "user_id": row["user_id"],
                "generation": row["generation"],
                "exchanges": json.loads(row["exchanges_json"]),
            }
            for row in rows
        ]

    def clear(self, identity=None):
        """Explicitly remove every lab trace; never silently filter by user."""
        with self._lock:
            with _transaction(self.db_path) as db:
                db.execute("DELETE FROM ai_http_traces")

    def clear_all(self):
        self.clear()

    def export_all(self):
        """Legacy archive compatibility; global traces remain persisted."""
        groups = {}
        for trace in self.list():
            key = (trace["user_id"], trace["generation"])
            groups.setdefault(key, []).append({
                "id": trace["id"], "timestamp": trace["timestamp"],
                "source": trace["source"], "exchanges": trace["exchanges"],
            })
        return [
            {"user_id": user, "generation": generation, "traces": traces}
            for (user, generation), traces in groups.items()
        ]
