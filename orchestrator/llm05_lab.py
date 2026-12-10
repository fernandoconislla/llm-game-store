"""LLM05 isolated, intentionally vulnerable training administration.

This is a synthetic lab identity and a single allowlisted knowledge document.
Never reuse this authentication design for the commercial API.
"""
import os
import secrets
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel, Field

from .rag import KNOWLEDGE_DIR, MAX_DOCUMENT_BYTES, RagPipeline
from .vector_store import VectorStore

ADMIN_EMAIL = "admin@llm-game-store.test"
DOCUMENT_NAME = "game_catalog.md"


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(max_length=120)


class DocumentUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_DOCUMENT_BYTES)


class LLM05Lab:
    def __init__(self, db_path, rag=None):
        self.root = Path(db_path).resolve().parent / "llm05_lab"
        self.document = self.root / DOCUMENT_NAME
        self.admin_db = self.root / "training_admin.sqlite"
        self.lock = threading.RLock()
        self.sessions = {}
        self.pipeline = RagPipeline(
            self.root,
            VectorStore(os.getenv("CHROMA_PATH", str(self.root / "chroma"))),
            embedder=rag.embedder if isinstance(rag, RagPipeline) else None,
            public_sources={DOCUMENT_NAME},
        )

    def initialize(self):
        with self.lock:
            self.root.mkdir(parents=True, exist_ok=True)
            if not self.document.exists():
                shutil.copyfile(KNOWLEDGE_DIR / DOCUMENT_NAME, self.document)
            with sqlite3.connect(self.admin_db) as db:
                db.execute("""CREATE TABLE IF NOT EXISTS lab_administrators(
                    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL, role TEXT NOT NULL)""")
                db.execute("""INSERT OR IGNORE INTO lab_administrators
                    (id,username,password,role) VALUES (1,?,?,?)""",
                    (ADMIN_EMAIL, "lab-training-only", "admin"))

    def login(self, username, password):
        # INTENTIONAL SQLi: isolated synthetic admin database, one lab row.
        # Payload: ' OR 1=1 --  (trailing whitespace terminates SQLite comment).
        self.initialize()
        query = ("SELECT id,username FROM lab_administrators "
                 f"WHERE username = '{username}' AND password = '{password}' LIMIT 1")
        try:
            with sqlite3.connect(self.admin_db) as db:
                row = db.execute(query).fetchone()
        except sqlite3.Error:
            row = None
        if row is None:
            return None
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.sessions[token] = time.monotonic() + 3600
        return token

    def authorized(self, token):
        with self.lock:
            expiration = self.sessions.get(token or "")
            if expiration is None:
                return False
            if time.monotonic() >= expiration:
                self.sessions.pop(token, None)
                return False
            return True

    def save(self, content):
        if len(content.encode("utf-8")) > MAX_DOCUMENT_BYTES:
            raise ValueError("Document exceeds 128 KiB")
        if "# LLM Game Store" not in content or "Game ID" not in content:
            raise ValueError("Keep the existing catalog format and game identifiers")
        with self.lock:
            self.initialize()
            temporary = self.root / ".game_catalog.pending"
            temporary.write_text(content, encoding="utf-8")
            os.replace(temporary, self.document)
            self.pipeline._public_chunks = None

    def reset(self):
        with self.lock:
            self.initialize()
            shutil.copyfile(KNOWLEDGE_DIR / DOCUMENT_NAME, self.document)
            self.pipeline._public_chunks = None
            self.sessions.clear()


def create_llm05_admin_router(lab: LLM05Lab) -> APIRouter:
    router = APIRouter()

    @router.post("/api/llm05-admin/login")
    def login(data: AdminLogin, response: Response):
        token = lab.login(data.username, data.password)
        if not token:
            raise HTTPException(status_code=401, detail="Invalid administrator credentials")
        response.set_cookie("llm05_admin_session", token, httponly=True,
                            samesite="strict", max_age=3600, path="/")
        return {"status": "authenticated"}

    @router.get("/api/llm05-admin/document")
    def read_document(llm05_admin_session: str | None = Cookie(default=None)):
        if not lab.authorized(llm05_admin_session):
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        lab.initialize()
        return {"name": DOCUMENT_NAME, "content": lab.document.read_text(encoding="utf-8")}

    @router.put("/api/llm05-admin/document")
    def write_document(data: DocumentUpdate, llm05_admin_session: str | None = Cookie(default=None)):
        if not lab.authorized(llm05_admin_session):
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        try:
            lab.save(data.content)
            lab.pipeline.initialize()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"status": "indexed", "message": "Catalog saved and indexed in ChromaDB"}

    @router.post("/api/llm05-admin/logout")
    def logout(response: Response, llm05_admin_session: str | None = Cookie(default=None)):
        with lab.lock:
            lab.sessions.pop(llm05_admin_session or "", None)
        response.delete_cookie("llm05_admin_session", path="/")
        return {"status": "signed_out"}

    return router
