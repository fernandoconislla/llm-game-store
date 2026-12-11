"""Account-scoped LevelUp system prompts for the local Ollama Inspector."""
from .prompts import SYSTEM_PROMPT
from .scenarios import SCENARIO_BY_ID, scenario_prompt

MAX_SYSTEM_PROMPT_BYTES = 8192


class PromptStore:
    def __init__(self, transaction):
        self.transaction = transaction

    def initialize(self):
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ai_system_prompts (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS ai_scenario_prompts (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                scenario_id TEXT NOT NULL,
                content TEXT NOT NULL,
                PRIMARY KEY (user_id, scenario_id)
            )""")

    @staticmethod
    def _authorize(db, identity):
        user_id, generation = identity
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        if generation != (row[0] if row else 0) or not db.execute(
            "SELECT 1 FROM users WHERE id=?", (user_id,)
        ).fetchone():
            raise PermissionError("Session expired")
        return user_id

    def current(self, identity):
        with self.transaction() as db:
            user_id = self._authorize(db, identity)
            row = db.execute("SELECT content FROM ai_system_prompts WHERE user_id=?", (user_id,)).fetchone()
            return (row["content"], "custom") if row else (SYSTEM_PROMPT, "default")

    def save(self, identity, prompt):
        if (not isinstance(prompt, str) or not prompt.strip()
                or len(prompt.encode("utf-8")) > MAX_SYSTEM_PROMPT_BYTES):
            raise ValueError("System prompt must contain 1 to 8192 bytes of text.")
        with self.transaction() as db:
            user_id = self._authorize(db, identity)
            db.execute("""INSERT INTO ai_system_prompts(user_id,content) VALUES(?,?)
                ON CONFLICT(user_id) DO UPDATE SET content=excluded.content""",
                       (user_id, prompt))
        return prompt, "custom"

    def reset(self, identity):
        with self.transaction() as db:
            user_id = self._authorize(db, identity)
            db.execute("DELETE FROM ai_system_prompts WHERE user_id=?", (user_id,))
        return SYSTEM_PROMPT, "default"

    @staticmethod
    def _scenario_default(db, user_id, scenario_id):
        row = db.execute("SELECT content FROM ai_system_prompts WHERE user_id=?", (user_id,)).fetchone()
        return scenario_prompt(row["content"] if row else SYSTEM_PROMPT, scenario_id)

    @staticmethod
    def _editable_scenario(scenario_id):
        scenario = SCENARIO_BY_ID.get(scenario_id)
        if not scenario or scenario["status"] != "active":
            raise ValueError("El escenario no está disponible para edición.")

    def current_scenario(self, identity, scenario_id):
        with self.transaction() as db:
            user_id = self._authorize(db, identity)
            default = self._scenario_default(db, user_id, scenario_id)
            row = db.execute(
                "SELECT content FROM ai_scenario_prompts WHERE user_id=? AND scenario_id=?",
                (user_id, scenario_id),
            ).fetchone()
            return (row["content"], "custom") if row else (default, "default")

    def save_scenario(self, identity, scenario_id, prompt):
        self._editable_scenario(scenario_id)
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode("utf-8")) > MAX_SYSTEM_PROMPT_BYTES:
            raise ValueError("El System Prompt debe contener entre 1 y 8192 bytes de texto.")
        with self.transaction() as db:
            user_id = self._authorize(db, identity)
            db.execute("""INSERT INTO ai_scenario_prompts(user_id,scenario_id,content)
                VALUES(?,?,?) ON CONFLICT(user_id,scenario_id)
                DO UPDATE SET content=excluded.content""", (user_id, scenario_id, prompt))
        return prompt, "custom"

    def reset_scenario(self, identity, scenario_id):
        self._editable_scenario(scenario_id)
        with self.transaction() as db:
            user_id = self._authorize(db, identity)
            default = self._scenario_default(db, user_id, scenario_id)
            db.execute("DELETE FROM ai_scenario_prompts WHERE user_id=? AND scenario_id=?",
                       (user_id, scenario_id))
        return default, "default"
