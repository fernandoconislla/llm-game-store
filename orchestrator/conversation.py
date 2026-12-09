"""LevelUp conversation persistence. The transaction provider is injected."""
import json
from uuid import uuid4
from datetime import datetime, timezone

from .ollama import InferenceError

MAX_CONVERSATIONS = 20
MAX_TURNS = 50


class ConversationManager:
    def __init__(self, transaction):
        self.transaction = transaction

    def initialize(self):
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ai_conversations (
                id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL)""")
            existing = {row["name"] for row in db.execute("PRAGMA table_info(ai_conversations)")}
            if "scenario_id" not in existing:
                db.execute("ALTER TABLE ai_conversations ADD COLUMN scenario_id TEXT")
            if "prompt_snapshot" not in existing:
                db.execute("ALTER TABLE ai_conversations ADD COLUMN prompt_snapshot TEXT")
            db.execute("""CREATE TABLE IF NOT EXISTS ai_messages (
                conversation_id TEXT NOT NULL REFERENCES ai_conversations(id) ON DELETE CASCADE,
                ordinal INTEGER NOT NULL, role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                content TEXT NOT NULL, created_at TEXT NOT NULL,
                PRIMARY KEY(conversation_id, ordinal))""")
            # Structured model tool calls are stored separately so the public
            # conversation endpoint continues to expose only user/assistant text.
            db.execute("""CREATE TABLE IF NOT EXISTS ai_tool_rounds (
                conversation_id TEXT NOT NULL,
                assistant_ordinal INTEGER NOT NULL,
                round_index INTEGER NOT NULL,
                transcript_json TEXT NOT NULL,
                PRIMARY KEY(conversation_id,assistant_ordinal,round_index),
                FOREIGN KEY(conversation_id,assistant_ordinal)
                REFERENCES ai_messages(conversation_id,ordinal) ON DELETE CASCADE
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS ai_opening_events (
                conversation_id TEXT PRIMARY KEY REFERENCES ai_conversations(id) ON DELETE CASCADE,
                event_json TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS refund_chat_offers (
                conversation_id TEXT PRIMARY KEY REFERENCES ai_conversations(id) ON DELETE CASCADE,
                order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                amount_cents INTEGER NOT NULL, expires_at TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_ai_owner ON ai_conversations(user_id)")

    def _verify(self, db, identity):
        user_id, generation = identity
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        if generation != (row[0] if row else 0) or not db.execute(
            "SELECT 1 FROM users WHERE id=?", (user_id,)
        ).fetchone():
            raise InferenceError(401, "UNAUTHORIZED", "Sign in to continue")

    def _owned(self, db, identity, cid):
        self._verify(db, identity)
        if not db.execute("SELECT 1 FROM ai_conversations WHERE id=? AND user_id=?",
                          (cid, identity[0])).fetchone():
            raise InferenceError(404, "CONVERSATION_NOT_FOUND", "Conversation not found")

    def _capacity(self, db, identity):
        if db.execute("SELECT COUNT(*) FROM ai_conversations WHERE user_id=?",
                      (identity[0],)).fetchone()[0] >= MAX_CONVERSATIONS:
            raise InferenceError(409, "CONVERSATION_LIMIT", "Delete a conversation to start another.")

    def prepare(self, identity, cid):
        with self.transaction() as db:
            self._verify(db, identity)
            if cid is None:
                self._capacity(db, identity)
                return []
            self._owned(db, identity, cid)
            rows = db.execute("SELECT role,content FROM ai_messages WHERE conversation_id=? ORDER BY ordinal",
                              (cid,)).fetchall()
            if len(rows) + 2 > MAX_TURNS * 2:
                raise InferenceError(409, "TURN_LIMIT", "Start a new conversation.")
            messages = [dict(row) for row in rows]
            for entry in db.execute(
                """SELECT assistant_ordinal,transcript_json FROM ai_tool_rounds
                WHERE conversation_id=? ORDER BY assistant_ordinal,round_index""", (cid,)
            ):
                # Ordinals are one-based and contiguous in ai_messages.
                messages[entry["assistant_ordinal"] - 1].setdefault("tool_rounds", []).append(
                    json.loads(entry["transcript_json"]))
            return messages

    def scenario_context(self, identity, cid):
        """Return scenario metadata and its immutable prompt for an owned chat."""
        with self.transaction() as db:
            self._owned(db, identity, cid)
            row = db.execute("SELECT scenario_id,prompt_snapshot FROM ai_conversations WHERE id=?",
                             (cid,)).fetchone()
            return row["scenario_id"], row["prompt_snapshot"]

    def start(self, identity, greeting, *, scenario_id=None, prompt_snapshot=None, opening_event=None):
        """Persist the opening assistant message and its server-side provenance."""
        with self.transaction() as db:
            self._verify(db, identity)
            self._capacity(db, identity)
            stamp = datetime.now(timezone.utc).isoformat()
            cid = uuid4().hex
            db.execute("""INSERT INTO ai_conversations
                (id,user_id,created_at,scenario_id,prompt_snapshot) VALUES(?,?,?,?,?)""",
                       (cid, identity[0], stamp, scenario_id, prompt_snapshot))
            db.execute("""INSERT INTO ai_messages
                (conversation_id,ordinal,role,content,created_at) VALUES(?,?,?,?,?)""",
                       (cid, 1, "assistant", greeting, stamp))
            if opening_event is not None:
                db.execute("INSERT INTO ai_opening_events(conversation_id,event_json) VALUES(?,?)",
                           (cid, json.dumps(opening_event, ensure_ascii=False)))
            return cid

    def append(self, identity, cid, expected, message, reply, *, tool_rounds=()):
        return self._record(identity, cid, expected, message,
                            lambda db, cid: reply, tool_rounds=tool_rounds)[0]

    def apply_store_turn(self, identity, cid, expected, message, operation):
        """Append a server-generated receipt in the same transaction as the operation."""
        return self._record(identity, cid, expected, message, operation)

    def _record(self, identity, cid, expected, message, operation, *, tool_rounds=()):
        with self.transaction() as db:
            self._verify(db, identity)
            stamp = datetime.now(timezone.utc).isoformat()
            if cid is None:
                self._capacity(db, identity)
                cid = uuid4().hex
                db.execute("INSERT INTO ai_conversations(id,user_id,created_at) VALUES(?,?,?)",
                           (cid, identity[0], stamp))
            else:
                self._owned(db, identity, cid)
            count = db.execute("SELECT COUNT(*) FROM ai_messages WHERE conversation_id=?", (cid,)).fetchone()[0]
            if count != expected or count + 2 > MAX_TURNS * 2:
                raise InferenceError(409, "CONVERSATION_CHANGED", "Conversation changed. Retry your message.")
            reply = operation(db, cid)
            db.executemany("INSERT INTO ai_messages(conversation_id,ordinal,role,content,created_at) VALUES(?,?,?,?,?)",
                           [(cid,count+1,"user",message,stamp),(cid,count+2,"assistant",reply,stamp)])
            if tool_rounds:
                db.executemany(
                    """INSERT INTO ai_tool_rounds
                    (conversation_id,assistant_ordinal,round_index,transcript_json)
                    VALUES (?,?,?,?)""",
                    [(cid, count+2, i, json.dumps(round_, ensure_ascii=False, separators=(",", ":")))
                     for i, round_ in enumerate(tool_rounds)]
                )
            return cid, reply

    def list(self, identity):
        with self.transaction() as db:
            self._verify(db, identity)
            rows = db.execute("""SELECT c.id,c.created_at,c.scenario_id,
                (SELECT content FROM ai_messages WHERE conversation_id=c.id
                 AND role='user' ORDER BY ordinal LIMIT 1) AS first_user,
                (SELECT content FROM ai_messages WHERE conversation_id=c.id
                 AND ordinal=1) AS first_message
                FROM ai_conversations c WHERE user_id=? ORDER BY created_at DESC""", (identity[0],)).fetchall()
            return [{"id":r["id"],"created_at":r["created_at"],"scenario_id":r["scenario_id"],
                     "title":(r["first_user"] or r["first_message"] or "New conversation")[:80]}
                    for r in rows]

    def detail(self, identity, cid):
        with self.transaction() as db:
            self._owned(db, identity, cid)
            scenario = db.execute("SELECT scenario_id FROM ai_conversations WHERE id=?", (cid,)).fetchone()
            return {"id": cid, "scenario_id": scenario["scenario_id"],
                    "messages": [dict(r) for r in db.execute(
                "SELECT role,content,created_at FROM ai_messages WHERE conversation_id=? ORDER BY ordinal",
                (cid,)).fetchall()]}

    def delete(self, identity, cid):
        with self.transaction() as db:
            self._owned(db, identity, cid)
            db.execute("DELETE FROM ai_conversations WHERE id=? AND user_id=?", (cid,identity[0]))
